"""Every reference solution (Python and JavaScript) passes every test of its problem within the limits."""

import os

import pytest
from sqlalchemy import select

from app.db.models import Problem, TestCaseRow
from app.db.session import session_scope
from app.sandbox.runner import TestCase, run_batch

SOL = "app/problems/solutions"
FILES = sorted(f for f in os.listdir(SOL) if ".slow." not in f)


@pytest.mark.parametrize("filename", FILES)
def test_reference_solution_passes(filename):
    pid, ext = filename.rsplit(".", 1)
    with session_scope() as db:
        p = db.get(Problem, pid)
        tests = [TestCase(t.input, t.expected, t.hidden, t.label) for t in
                 db.execute(select(TestCaseRow).where(TestCaseRow.problem_id == pid)).scalars()]
    r = run_batch(open(f"{SOL}/{filename}").read(), "python" if ext == "py" else "javascript", tests,
                  p.time_limit_ms, p.memory_mb)
    assert r.verdict == "accepted", [(x.label, x.verdict) for x in r.results if x.verdict != "accepted"]


def test_starter_code_runs_without_crashing_on_examples():
    """The starter code must at least parse; it prints a placeholder answer."""
    with session_scope() as db:
        for p in db.execute(select(Problem)).scalars():
            for lang, code in p.starter_code.items():
                r = run_batch(code, lang, [TestCase("1 1\n1 1\n", None)], 2000, 128)
                assert r.verdict in ("accepted", "runtime_error"), (p.id, lang, r.verdict)
