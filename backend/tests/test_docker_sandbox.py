"""The Docker sandbox backend, end to end. Needs Docker and the sandbox image, so it runs in CI:
    docker build -f sandbox/Dockerfile -t interview-sandbox:latest .
    DOCKER_SANDBOX_TEST=1 pytest tests/test_docker_sandbox.py
"""

import os

import pytest

from app.sandbox import backends
from app.sandbox.runner import TestCase

pytestmark = pytest.mark.skipif(os.environ.get("DOCKER_SANDBOX_TEST") != "1", reason="needs Docker and the sandbox image")
T = [TestCase("3 4\n", "7"), TestCase("10 5\n", "15", hidden=True, label="hidden")]


@pytest.fixture(autouse=True)
def docker_mode(monkeypatch):
    monkeypatch.setattr(backends.settings, "sandbox", "docker")


@pytest.mark.parametrize("language,code,verdict", [
    ("python", "a, b = map(int, input().split())\nprint(a + b)", "accepted"),
    ("javascript", "const [a,b]=require('fs').readFileSync(0,'utf8').trim().split(' ').map(Number);console.log(a+b)", "accepted"),
    ("python", "while True: pass", "time_limit"),
    ("python", "import os\nwhile True: os.fork()", "runtime_error"),
    ("python", "import socket\nsocket.create_connection(('1.1.1.1', 80), timeout=2)", "runtime_error"),
    ("python", "x = []\nwhile True: x.append(' ' * 10**7)", "memory_limit"),
    ("python", "open('/etc/evil', 'w').write('x')", "runtime_error"),
])
def test_docker_backend(language, code, verdict):
    r = backends.run(code, language, T, 1000, 128)
    assert r.verdict == verdict, (r.verdict, r.message, [x.stderr[-200:] for x in r.results])
    assert r.results[1].stdout == ""                  # hidden test output never leaves the container


def test_status_reports_the_image():
    assert backends.status() == {"backend": "docker", "ready": True, "detail": "image found"}
