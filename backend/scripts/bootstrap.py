"""Prepare a database: migrations, demo users, the problem bank, and a demo interview.

    python -m scripts.bootstrap            (from backend/)
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.db.models import Interview, Problem, TestCaseRow, User  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.problems.catalog import build  # noqa: E402
from app.security.auth import hash_invite, hash_password  # noqa: E402

DEMO_PASSWORD = "demo1234"
DEMO_INVITE = "demo-candidate-link"       # demo mode only: a fixed candidate link so the live demo is easy to try


def migrate() -> None:
    print("==> Applying migrations")
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")


def seed_users() -> None:
    with session_scope() as db:
        for uid, name, email, role in [("USR-001", "Ira Interviewer", "interviewer@demo.dev", "interviewer"),
                                       ("USR-002", "Arun Admin", "admin@demo.dev", "admin")]:
            if not db.get(User, uid):
                db.add(User(id=uid, name=name, email=email, role=role, password_hash=hash_password(DEMO_PASSWORD)))


def seed_problems() -> None:
    """Upsert every problem and rebuild its tests (expected outputs come from the reference solutions)."""
    specs = build()
    with session_scope() as db:
        for s in specs:
            p = db.get(Problem, s.id) or Problem(id=s.id)
            p.title, p.difficulty, p.tags, p.statement_md = s.title, s.difficulty, s.tags, s.statement
            p.starter_code, p.time_limit_ms, p.memory_mb = s.starter, s.time_limit_ms, s.memory_mb
            p.follow_ups, p.expected_complexity = s.follow_ups, s.expected_complexity
            db.merge(p)
            db.flush()
            db.execute(delete(TestCaseRow).where(TestCaseRow.problem_id == s.id))
            cases = [(i, False, f"Example {k + 1}") for k, i in enumerate(s.public)] + \
                    [(i, True, label) for label, i in s.hidden]
            for idx, (inp, hidden, label) in enumerate(cases):
                db.add(TestCaseRow(problem_id=s.id, idx=idx, input=inp, expected=s.solve(inp), hidden=hidden,
                                   label=label))
    print(f"==> {len(specs)} problems ready")


def seed_demo_interview() -> None:
    if not settings.demo_mode:
        return
    with session_scope() as db:
        if db.execute(select(Interview).where(Interview.id == "INT-DEMO")).scalar_one_or_none():
            return
        starter = db.get(Problem, "two-sum").starter_code["python"]
        db.add(Interview(id="INT-DEMO", title="Backend Engineer, round 1", candidate_name="Sam Candidate", code=starter,
                         candidate_email="sam@example.com", interviewer_id="USR-001", problem_id="two-sum",
                         language="python", duration_min=45, invite_hash=hash_invite(DEMO_INVITE),
                         invite_expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=3650)))
    print(f"==> Demo interview ready (candidate link: /join/{DEMO_INVITE})")


def main() -> None:
    migrate()
    seed_users()
    seed_problems()
    seed_demo_interview()
    print("==> Ready")


if __name__ == "__main__":
    main()
