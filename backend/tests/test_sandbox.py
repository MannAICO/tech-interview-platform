"""The sandbox must contain hostile code: endless loops, fork bombs, shells, network, memory and output floods."""

import os

import pytest

from app.sandbox.limits import seccomp_available
from app.sandbox.runner import TestCase, normalize, run_batch

T = [TestCase("3 4\n", "7")]
ATTACKS = [
    ("python", "while True: pass", "time_limit"),
    ("javascript", "while (true) {}", "time_limit"),
    ("python", "import time\ntime.sleep(30)", "time_limit"),
    ("python", "import os\nwhile True: os.fork()", "runtime_error"),
    ("python", "import subprocess\nsubprocess.run(['ls', '/'])", "runtime_error"),
    ("javascript", "require('child_process').execSync('ls /')", "runtime_error"),
    ("python", "import socket\nsocket.create_connection(('1.1.1.1', 80), timeout=2)", "runtime_error"),
    ("javascript", "require('net').connect(80, '1.1.1.1').on('error', e => { console.error(e.message); process.exit(1) })", "runtime_error"),
    ("python", "x = []\nwhile True: x.append(' ' * 10**7)", "memory_limit"),
    ("javascript", "let a = []; while (true) a.push(new Array(1e6).fill(1))", "memory_limit"),
    ("python", "while True: print('x' * 1000)", "output_limit"),
]


def test_filter_is_available():
    ok, why = seccomp_available()
    assert ok, why


@pytest.mark.parametrize("language,code,verdict", ATTACKS)
def test_attacks_are_contained(language, code, verdict):
    r = run_batch(code, language, T, time_limit_ms=1000, memory_mb=128)
    assert r.verdict == verdict, (r.verdict, r.results[0].stderr[-300:] if r.results else r.message)


def test_correct_and_wrong_answers():
    assert run_batch("a, b = map(int, input().split())\nprint(a + b)", "python", T, 1000, 128).verdict == "accepted"
    assert run_batch("console.log(7)", "javascript", T, 1000, 128).verdict == "accepted"
    assert run_batch("print(8)", "python", T, 1000, 128).verdict == "wrong_answer"
    assert run_batch("raise ValueError('boom')", "python", T, 1000, 128).verdict == "runtime_error"


def test_environment_is_empty_and_hidden_output_is_dropped():
    r = run_batch("import os\nprint(sorted(os.environ))", "python",
                  [TestCase("", None, False, "custom"), TestCase("", "x", True, "secret")], 1000, 128)
    assert "PATH" in r.results[0].stdout and "DATABASE_URL" not in r.results[0].stdout
    assert r.results[1].stdout == "" and r.results[1].hidden


def test_tests_are_skipped_after_two_timeouts():
    tests = [TestCase("", "1", True, f"t{i}") for i in range(5)]
    r = run_batch("while True: pass", "python", tests, 500, 128)
    assert [x.verdict for x in r.results] == ["time_limit", "time_limit", "skipped", "skipped", "skipped"]


def test_normalize_ignores_trailing_whitespace_only():
    assert normalize("1 2  \n3\n\n") == normalize("1 2\n3")
    assert normalize("1 2") != normalize("1  2")


def test_code_size_limit():
    assert run_batch("#" * 70_000, "python", T, 1000, 128).verdict == "system_error"


def _out(code):
    r = run_batch(code, "python", [TestCase("", None)], 2000, 128)
    return (r.results[0].stdout + r.results[0].stderr).strip()


def test_cannot_signal_other_processes():
    import subprocess
    victim = subprocess.Popen(["sleep", "30"])
    try:
        assert "PermissionError" in _out(f"import os\nos.kill({victim.pid}, 9)")
        assert victim.poll() is None
    finally:
        victim.kill()


@pytest.mark.skipif(os.geteuid() != 0, reason="user separation needs root, as in the Docker image")
def test_cannot_read_server_secrets_or_other_runs(tmp_path):
    import subprocess
    server = subprocess.Popen(["sleep", "30"], env={"PATH": os.environ["PATH"], "FAKE_SECRET": "db-password"})
    try:
        assert "PermissionError" in _out(f"open('/proc/{server.pid}/environ').read()")
    finally:
        server.kill()
    private = tmp_path / "app.py"
    private.write_text("secret")
    private.chmod(0o600)
    assert "PermissionError" in _out(f"open({str(private)!r}).read()")
    assert _out("import os\nprint(os.getuid())") != _out("import os\nprint(os.getuid())")
