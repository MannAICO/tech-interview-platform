"""Ordinary Python that candidates write must work the way it does on their own computer."""

import pytest

from app.sandbox.runner import TestCase, run_batch


def run(code, stdin="", expected="ok\n"):
    return run_batch(code, "python", [TestCase(stdin, expected, False, "t")], 2000, 128)


@pytest.mark.parametrize("code", [
    "print('ok')\nexit()\nprint('no')",
    "print('ok')\nquit()",
    "print('ok')\nexit(0)",
    "import sys\nprint('ok')\nsys.exit()",
    "if __name__ == '__main__':\n    print('ok')",
    "from dataclasses import dataclass\n@dataclass\nclass A:\n    x: str\ndef f():\n    return g()\ndef g():\n    return A('ok').x\nprint(f())",
    "import sys\nsys.setrecursionlimit(20000)\ndef d(n):\n    return 0 if n == 0 else d(n - 1)\nd(10000)\nprint('ok')",
])
def test_normal_programs_work(code):
    r = run(code)
    assert r.verdict == "accepted", r.results[0].stderr


def test_errors_show_only_the_candidates_code():
    err = run("def f():\n    return 1 / 0\nf()").results[0]
    assert err.verdict == "runtime_error" and "ZeroDivisionError" in err.stderr
    assert 'File "main.py", line 2' in err.stderr and "<string>" not in err.stderr and "_start" not in err.stderr
    syntax = run("print('a'").results[0]
    assert "SyntaxError" in syntax.stderr and "<string>" not in syntax.stderr
    assert run("exit(3)").verdict == "runtime_error"


def test_server_packages_stay_out_of_reach():
    assert "ModuleNotFoundError" in run("import sqlalchemy").results[0].stderr
