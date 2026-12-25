"""Operating-system limits applied to a candidate's program just before it starts.

Three layers, all set in the child process between fork and exec (so they cover the interpreter and everything it does):

1. Resource limits (setrlimit): CPU seconds, address space, output file size, open files, no core dumps.
2. A seccomp system-call filter:
   - no new processes: fork/vfork are refused and clone is only allowed for threads (stops fork bombs and shell-outs)
   - no network: socket() is refused for everything except local Unix sockets
   - no debugging other processes, mounting, namespaces, kernel keyrings, BPF, perf, io_uring
3. Hygiene: its own process group (so a timeout kills everything), an empty environment, a fresh temp directory,
   and, when the worker runs as root (Docker image), a switch to a throw-away user id that owns nothing.

The filter is "fail closed": if it can't be installed, the program is not run.
"""

from __future__ import annotations

import errno
import os
import resource
from dataclasses import dataclass

try:
    import pyseccomp as sc
except Exception:            # libseccomp missing: seccomp_available() reports it and runs are refused
    sc = None

CLONE_THREAD = 0x00010000
AF_UNIX = 1

BLOCKED = ["ptrace", "process_vm_readv", "process_vm_writev", "mount", "umount2", "pivot_root", "chroot",
           "unshare", "setns", "kexec_load", "kexec_file_load", "bpf", "perf_event_open", "keyctl", "add_key",
           "request_key", "userfaultfd", "io_uring_setup", "io_uring_enter", "io_uring_register",
           "personality", "acct", "swapon", "swapoff", "reboot", "init_module", "finit_module",
           "delete_module", "iopl", "ioperm", "settimeofday", "clock_settime", "sethostname", "setdomainname",
           "fork", "vfork", "tkill", "pidfd_open", "pidfd_send_signal", "pidfd_getfd", "rt_sigqueueinfo",
           "rt_tgsigqueueinfo"]


@dataclass(frozen=True)
class Limits:
    cpu_seconds: int          # hard CPU-time limit (the kernel kills with SIGXCPU/SIGKILL past it)
    address_space_mb: int     # virtual memory ceiling
    file_size_kb: int = 1024  # biggest file the program may write
    open_files: int = 64


def seccomp_available() -> tuple[bool, str]:
    if sc is None:
        return False, "libseccomp is not installed"
    try:
        with open(os.devnull, "wb") as out:
            _build_filter().export_bpf(out)
        return True, "ok"
    except Exception as e:  # pragma: no cover - depends on the host
        return False, f"seccomp filter can't be built: {e}"


def _build_filter():
    f = sc.SyscallFilter(sc.ALLOW)
    deny = sc.ERRNO(errno.EPERM)
    for name in BLOCKED:
        try:
            f.add_rule(deny, name)
        except Exception:
            pass                                  # syscall doesn't exist on this architecture
    # threads only: clone without CLONE_THREAD would create a new process
    f.add_rule(deny, "clone", sc.Arg(0, sc.MASKED_EQ, CLONE_THREAD, 0))
    # clone3 passes its flags in memory, which seccomp can't read; "not implemented" makes libc fall back to clone
    f.add_rule(sc.ERRNO(errno.ENOSYS), "clone3")
    # signals: a program may only signal itself (the filter is built after fork, and exec keeps the same pid)
    me = os.getpid()
    for name in ("kill", "tgkill"):
        f.add_rule(deny, name, sc.Arg(0, sc.NE, me))
    # network: only local Unix sockets
    f.add_rule(sc.ERRNO(errno.EACCES), "socket", sc.Arg(0, sc.NE, AF_UNIX))
    return f


def make_preexec(limits: Limits, workdir: str, run_uid: int | None):
    """Returns the function the child runs between fork and exec. Raising here aborts the exec (fail closed)."""
    def preexec() -> None:
        os.setsid()                                            # own process group, so a timeout can kill it all
        mb = 1024 * 1024
        resource.setrlimit(resource.RLIMIT_CPU, (limits.cpu_seconds, limits.cpu_seconds + 1))
        resource.setrlimit(resource.RLIMIT_AS, (limits.address_space_mb * mb, limits.address_space_mb * mb))
        resource.setrlimit(resource.RLIMIT_FSIZE, (limits.file_size_kb * 1024, limits.file_size_kb * 1024))
        resource.setrlimit(resource.RLIMIT_NOFILE, (limits.open_files, limits.open_files))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        os.chdir(workdir)
        if run_uid is not None:
            os.setgroups([])
            os.setgid(run_uid)
            os.setuid(run_uid)
        if sc is None:
            raise RuntimeError("seccomp unavailable")
        _build_filter().load()                                 # also sets no_new_privs
    return preexec
