"""Two ways to run a batch of tests.

- process: in the worker itself, under the OS limits in limits.py (seccomp, rlimits, no network, no new processes).
  Used where Docker isn't available, such as a free hosting plan.
- docker: inside a fresh container per batch, which adds its own walls on top of the same limits: no network at all,
  read-only filesystem, a memory and process cap enforced by the kernel's cgroups, all Linux capabilities dropped.
  Recommended for production.
"""

from __future__ import annotations

import json
import os
import subprocess

from ..config import settings
from .limits import seccomp_available
from .runner import BatchResult, TestCase, TestResult, run_batch


def run(code: str, language: str, tests: list[TestCase], time_limit_ms: int, memory_mb: int) -> BatchResult:
    if settings.sandbox == "docker":
        return _docker(code, language, tests, time_limit_ms, memory_mb)
    ok, why = seccomp_available()
    if not ok:
        return BatchResult("system_error", 0, len(tests), 0, 0, message=f"Sandbox unavailable ({why}); not run.")
    return run_batch(code, language, tests, time_limit_ms, memory_mb)


def docker_argv(memory_mb: int) -> list[str]:
    return ["docker", "run", "--rm", "-i", "--network", "none", "--read-only",
            "--tmpfs", "/tmp:rw,size=32m,mode=1777", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--pids-limit", "64",
            "--memory", f"{memory_mb + 384}m", "--memory-swap", f"{memory_mb + 384}m",
            "--cpus", str(settings.sandbox_cpus), "--user", "65534:65534",   # nobody, with no capabilities
            settings.sandbox_image]


def _docker(code, language, tests, time_limit_ms, memory_mb) -> BatchResult:
    job = {"code": code, "language": language, "time_limit_ms": time_limit_ms, "memory_mb": memory_mb,
           "tests": [t.__dict__ for t in tests]}
    budget = len(tests) * (time_limit_ms / 1000 * 2 + 1.5) + 15
    try:
        p = subprocess.run(docker_argv(memory_mb), input=json.dumps(job), capture_output=True, text=True,
                           timeout=budget)
        data = json.loads(p.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError) as e:
        return BatchResult("system_error", 0, len(tests), 0, 0, message=f"Docker sandbox failed: {type(e).__name__}")
    results = [TestResult(**r) for r in data.pop("results")]
    return BatchResult(**data, results=results)


def status() -> dict:
    if settings.sandbox == "docker":
        try:
            ok = subprocess.run(["docker", "image", "inspect", settings.sandbox_image], capture_output=True,
                                timeout=10).returncode == 0
        except Exception:
            ok = False
        return {"backend": "docker", "ready": ok, "detail": "image found" if ok else "sandbox image not found"}
    ok, why = seccomp_available()
    if ok and os.geteuid() != 0:
        why = "development only: not running as root, so code runs as the same user as the app"
    return {"backend": "process", "ready": ok, "detail": why}
