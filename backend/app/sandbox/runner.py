"""Runs a candidate's program against test cases under OS limits and judges the output.

This module is the sandbox's inner layer. It's used directly by the worker ("process" backend), and also inside a
throw-away Docker container ("docker" backend), where Docker adds a second wall around it.
"""

from __future__ import annotations

import ctypes
import math
import os
import secrets
import selectors
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from dataclasses import asdict, dataclass, field

from . import languages
from .limits import Limits, make_preexec

STDOUT_CAP = 4 * 1024 * 1024        # more output than this = Output limit exceeded
STDERR_CAP = 64 * 1024
SHOW_CHARS = 2000                   # how much output is kept for display
MAX_CODE_BYTES = 64 * 1024
MAX_TLE_BEFORE_SKIP = 2             # after two time-outs, the remaining tests are skipped to save worker time

VERDICTS = ("accepted", "wrong_answer", "time_limit", "memory_limit", "runtime_error", "output_limit",
            "skipped", "system_error")


@dataclass
class TestCase:
    __test__ = False                # not a pytest test class
    input: str
    expected: str | None = None     # None = custom input: just show the output
    hidden: bool = False
    label: str = ""


@dataclass
class TestResult:
    __test__ = False
    index: int
    verdict: str
    time_ms: int
    memory_kb: int
    hidden: bool
    label: str
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None


@dataclass
class BatchResult:
    verdict: str
    passed: int
    total: int
    max_time_ms: int
    max_memory_kb: int
    results: list[TestResult] = field(default_factory=list)
    message: str = ""

    def to_dict(self) -> dict:
        return {**asdict(self), "results": [asdict(r) for r in self.results]}


def protect_current_process() -> None:
    """Make this process non-dumpable so code running as the same user can't read its memory or environment
    (database password, API keys) through /proc."""
    try:
        ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0)     # PR_SET_DUMPABLE = 4
    except Exception:
        pass


def normalize(text: str) -> str:
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def _feed(stream, data: bytes) -> None:
    try:
        stream.write(data)
    except (BrokenPipeError, OSError):
        pass                        # the program exited without reading all its input
    finally:
        try:
            stream.close()
        except OSError:
            pass


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def run_one(argv: list[str], workdir: str, stdin: str, limits: Limits, time_limit_ms: int,
            run_uid: int | None) -> dict:
    """Run once. Returns raw facts: stdout, stderr, exit code / signal, CPU time, peak memory, and why it stopped."""
    wall_limit = time_limit_ms / 1000 * 2 + 1.0           # sleeping programs use no CPU; stop them too
    started = time.monotonic()
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                cwd=workdir, env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8",
                                                  "HOME": workdir, "PYTHONHASHSEED": "0"},
                                preexec_fn=make_preexec(limits, workdir, run_uid), close_fds=True)
    except subprocess.SubprocessError as e:                # the limits or the filter couldn't be applied
        return {"stop": "sandbox_failed", "error": str(e)}
    feeder = threading.Thread(target=_feed, args=(proc.stdin, stdin.encode()), daemon=True)
    feeder.start()

    out, err = bytearray(), bytearray()
    stop = None
    sel = selectors.DefaultSelector()
    sel.register(proc.stdout, selectors.EVENT_READ, out)
    sel.register(proc.stderr, selectors.EVENT_READ, err)
    open_streams = 2
    while open_streams:
        remaining = wall_limit - (time.monotonic() - started)
        if remaining <= 0:
            stop = "wall_timeout"
            break
        for key, _ in sel.select(timeout=min(remaining, 0.2)):
            chunk = os.read(key.fileobj.fileno(), 65536)
            if not chunk:
                sel.unregister(key.fileobj)
                open_streams -= 1
                continue
            buf = key.data
            buf.extend(chunk)
            if buf is out and len(out) > STDOUT_CAP:
                stop = "output_limit"
                break
            if buf is err and len(err) > STDERR_CAP:
                del err[STDERR_CAP:]
        if stop:
            break
    if stop:
        _kill_group(proc)
    _, status, usage = os.wait4(proc.pid, 0)
    _kill_group(proc)                                     # anything it left behind (threads die with it)
    sel.close()
    for s in (proc.stdout, proc.stderr):
        s.close()
    feeder.join(timeout=1)
    return {"stop": stop, "status": status, "cpu_ms": int((usage.ru_utime + usage.ru_stime) * 1000),
            "wall_ms": int((time.monotonic() - started) * 1000), "memory_kb": int(usage.ru_maxrss),
            "stdout": out.decode("utf-8", "replace"), "stderr": err.decode("utf-8", "replace")}


MEMORY_MARKERS = ("MemoryError", "heap out of memory", "Fatal process out of memory", "Cannot allocate memory",
                  "Allocation failed")


def judge(raw: dict, test: TestCase, time_limit_ms: int) -> tuple[str, int | None]:
    if raw["stop"] == "sandbox_failed":
        return "system_error", None
    status = raw["status"]
    code = os.waitstatus_to_exitcode(status)
    if raw["stop"] == "output_limit":
        return "output_limit", code
    if raw["stop"] == "wall_timeout" or raw["cpu_ms"] > time_limit_ms:
        return "time_limit", code
    if code < 0:                                          # killed by a signal
        sig = -code
        if sig in (signal.SIGXCPU, signal.SIGKILL):
            return "time_limit", code
        if any(m in raw["stderr"] for m in MEMORY_MARKERS):
            return "memory_limit", code
        return "runtime_error", code
    if code != 0:
        if any(m in raw["stderr"] for m in MEMORY_MARKERS):
            return "memory_limit", code
        return "runtime_error", code
    if test.expected is None:
        return "accepted", code                           # custom input: nothing to compare
    return ("accepted" if normalize(raw["stdout"]) == normalize(test.expected) else "wrong_answer"), code


def run_batch(code: str, language: str, tests: list[TestCase], time_limit_ms: int, memory_mb: int) -> BatchResult:
    """Write the program to a fresh temp folder and run it on each test. Hidden tests never return their output."""
    lang = languages.get(language)
    if len(code.encode()) > MAX_CODE_BYTES:
        return BatchResult("system_error", 0, len(tests), 0, 0, message="Code is larger than 64 KB")
    # as root: a different throw-away user per batch, so runs can't touch the app, the workers or each other
    run_uid = 20000 + secrets.randbelow(40000) if os.geteuid() == 0 else None
    workdir = tempfile.mkdtemp(prefix="run-")
    try:
        path = os.path.join(workdir, lang.filename)
        with open(path, "w") as f:
            f.write(code)
        if run_uid is not None:
            os.chown(workdir, 0, run_uid)
            os.chown(path, 0, run_uid)
        os.chmod(workdir, 0o750)
        os.chmod(path, 0o640)
        limits = Limits(cpu_seconds=math.ceil(time_limit_ms / 1000) + 1,
                        address_space_mb=lang.address_space(memory_mb))
        argv = lang.argv(memory_mb)
        results: list[TestResult] = []
        timeouts = 0
        for i, t in enumerate(tests):
            if timeouts >= MAX_TLE_BEFORE_SKIP:
                results.append(TestResult(i, "skipped", 0, 0, t.hidden, t.label))
                continue
            raw = run_one(argv, workdir, t.input, limits, time_limit_ms, run_uid)
            verdict, exit_code = judge(raw, t, time_limit_ms)
            if verdict == "time_limit":
                timeouts += 1
            if verdict == "system_error":
                return BatchResult("system_error", 0, len(tests), 0, 0, message="The sandbox could not start "
                                   "the program safely, so it was not run.")
            show = not t.hidden
            results.append(TestResult(
                i, verdict, min(raw["cpu_ms"], time_limit_ms * 2), raw["memory_kb"], t.hidden, t.label,
                stdout=raw["stdout"][:SHOW_CHARS] if show else "",
                stderr=_clean_stderr(raw["stderr"], workdir)[:SHOW_CHARS] if show else "",
                exit_code=exit_code))
        passed = sum(r.verdict == "accepted" for r in results)
        failed = [r for r in results if r.verdict not in ("accepted", "skipped")]
        overall = "accepted" if passed == len(results) else (failed[0].verdict if failed else "skipped")
        return BatchResult(overall, passed, len(results), max((r.time_ms for r in results), default=0),
                           max((r.memory_kb for r in results), default=0), results)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _clean_stderr(text: str, workdir: str) -> str:
    return text.replace(workdir + "/", "").replace(workdir, ".")
