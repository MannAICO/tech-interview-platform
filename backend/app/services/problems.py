"""Problems written by interviewers: save, check against a reference solution, publish, delete."""

from __future__ import annotations

import secrets

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..db.models import Interview, Problem, Submission, TestCaseRow, User
from ..jobs import queue
from . import audit
from .interviews import check_language
from .views import now

MAX_PER_USER = 50
STARTER = {
    "python": """import sys

data = sys.stdin.read()

# write your solution here, then print the answer
""",
    "javascript": """const data = require("fs").readFileSync(0, "utf8");

// write your solution here, then print the answer with console.log
""",
}


def _line(text: str) -> str:
    return text if text.endswith("\n") else text + "\n"


def _own_draft(db: Session, user: User, problem_id: str) -> Problem:
    p = db.get(Problem, problem_id)
    if not p or p.created_by is None or (user.role != "admin" and p.created_by != user.id):
        raise HTTPException(404, "Problem not found")
    if p.ready:
        raise HTTPException(409, "This problem is already published, so it can't be changed")
    return p


def save(db: Session, user: User, body, problem_id: str | None = None) -> Problem:
    """Create or update a problem. With a solution it stays a draft while a worker checks it in the sandbox."""
    if problem_id:
        p = _own_draft(db, user, problem_id)
    else:
        mine = db.execute(select(func.count()).select_from(Problem).where(Problem.created_by == user.id)).scalar_one()
        if mine >= MAX_PER_USER:
            raise HTTPException(409, f"You already have {MAX_PER_USER} problems. Delete one first.")
        p = Problem(id=f"custom-{secrets.token_hex(4)}", created_by=user.id, created_at=now())
        db.add(p)
    p.title, p.difficulty, p.statement_md = body.title.strip(), body.difficulty, body.statement.strip()
    p.tags = [t.strip().lower()[:40] for t in body.tags if t.strip()] or ["custom"]
    p.starter_code = {lang: (body.starter_code.get(lang) or "").strip("\n") + "\n"
                      if (body.starter_code.get(lang) or "").strip() else default for lang, default in STARTER.items()}
    p.time_limit_ms, p.memory_mb = body.time_limit_ms, 128
    p.follow_ups = [f.strip() for f in body.follow_ups if f.strip()]
    p.expected_complexity = body.expected_complexity.strip()
    p.ready, p.check_submission_id = True, None
    db.flush()
    db.execute(delete(TestCaseRow).where(TestCaseRow.problem_id == p.id))
    cases = [(t, False, f"Example {i + 1}") for i, t in enumerate(body.examples)] + \
            [(t, True, t.label.strip() or f"Hidden {i + 1}") for i, t in enumerate(body.hidden)]
    for idx, (t, hidden, label) in enumerate(cases):
        db.add(TestCaseRow(problem_id=p.id, idx=idx, input=_line(t.input), expected=_line(t.expected), hidden=hidden,
                           label=label))
    if body.solution and body.solution.code.strip():
        check_language(body.solution.language)
        db.flush()
        sub = queue.enqueue(db, Submission(problem_id=p.id, language=body.solution.language, code=body.solution.code,
                                           kind="check", queued_at=now()))
        p.ready, p.check_submission_id = False, sub.id
    audit.record(db, user.id, "problem.saved", p.id, {"ready": p.ready, "tests": len(cases)})
    return p


def publish(db: Session, user: User, problem_id: str) -> Problem:
    p = _own_draft(db, user, problem_id)
    check = db.get(Submission, p.check_submission_id) if p.check_submission_id else None
    if not check or check.verdict != "accepted":
        raise HTTPException(409, "Your solution hasn't passed every test yet")
    p.ready = True
    audit.record(db, user.id, "problem.published", p.id)
    return p


def remove(db: Session, user: User, problem_id: str) -> None:
    p = db.get(Problem, problem_id)
    if not p or p.created_by is None or (user.role != "admin" and p.created_by != user.id):
        raise HTTPException(404, "Only problems you wrote can be deleted")
    used = db.execute(select(Interview.id).where(Interview.problem_id == p.id).limit(1)).first() or db.execute(
        select(Submission.id).where(Submission.problem_id == p.id, Submission.interview_id.isnot(None)).limit(1)).first()
    if used:
        raise HTTPException(409, "This problem was used in an interview, so it's kept for the record")
    if db.execute(select(Submission.id).where(Submission.problem_id == p.id, Submission.status == "running")).first():
        raise HTTPException(409, "A run of this problem is still going. Try again in a few seconds.")
    db.execute(delete(Submission).where(Submission.problem_id == p.id))
    db.execute(delete(TestCaseRow).where(TestCaseRow.problem_id == p.id))
    db.delete(p)
    audit.record(db, user.id, "problem.deleted", problem_id)
