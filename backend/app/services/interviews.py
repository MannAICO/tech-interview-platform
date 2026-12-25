"""Interview lifecycle: create, start, change problem, save code, queue runs, end."""

from __future__ import annotations

import secrets
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db.models import CodeSnapshot, Interview, Problem, Submission, User
from ..jobs import queue
from ..sandbox import languages
from ..sandbox.runner import MAX_CODE_BYTES
from ..security.auth import new_invite
from . import audit
from .views import now

SNAPSHOT_EVERY_SECONDS = 3
MAX_CUSTOM_INPUT = 64 * 1024


def check_language(language: str) -> None:
    try:
        languages.get(language)
    except ValueError as e:
        raise HTTPException(422, str(e))


def new_id() -> str:
    return "INT-" + secrets.token_hex(3).upper()


def create(db: Session, user: User, title: str, candidate_name: str, candidate_email: str, problem_id: str,
           language: str, duration_min: int, job_description: str = "", plan: dict | None = None
           ) -> tuple[Interview, str]:
    p = db.get(Problem, problem_id)
    if not p or not p.ready:
        raise HTTPException(404, "Problem not found")
    check_language(language)
    token, token_hash = new_invite()
    iv = Interview(id=new_id(), title=title.strip()[:160] or "Technical interview",
                   candidate_name=candidate_name.strip()[:120], candidate_email=candidate_email.strip()[:200],
                   interviewer_id=user.id, problem_id=problem_id, language=language,
                   duration_min=max(10, min(duration_min, 180)), invite_hash=token_hash,
                   invite_expires_at=now() + timedelta(days=settings.invite_days),
                   job_description=job_description[:8000], plan=plan,
                   code=db.get(Problem, problem_id).starter_code.get(language, ""))
    db.add(iv)
    audit.record(db, user.id, "interview.created", iv.id, {"candidate": iv.candidate_name, "problem": problem_id})
    return iv, token


def new_link(db: Session, user: User, iv: Interview) -> str:
    token, token_hash = new_invite()
    iv.invite_hash, iv.invite_expires_at = token_hash, now() + timedelta(days=settings.invite_days)
    audit.record(db, user.id, "interview.link_reset", iv.id)
    return token


def start(db: Session, iv: Interview, actor: str) -> bool:
    """Start the clock the first time the candidate joins (or the interviewer presses Start)."""
    if iv.status != "scheduled":
        return False
    iv.status, iv.started_at = "live", now()
    audit.record(db, actor, "interview.started", iv.id)
    return True


def end(db: Session, iv: Interview, user: User) -> None:
    if iv.status in ("completed", "cancelled"):
        raise HTTPException(409, f"Interview is already {iv.status}")
    iv.status, iv.ended_at = "completed", now()
    snapshot(db, iv, force=True)
    audit.record(db, user.id, "interview.ended", iv.id)


def change_problem(db: Session, iv: Interview, user: User, problem_id: str) -> Problem:
    if iv.status in ("completed", "cancelled"):
        raise HTTPException(409, "Interview has ended")
    p = db.get(Problem, problem_id)
    if not p or not p.ready:
        raise HTTPException(404, "Problem not found")
    snapshot(db, iv, force=True)
    iv.problem_id, iv.code = problem_id, p.starter_code.get(iv.language, "")
    snapshot(db, iv, force=True)
    audit.record(db, user.id, "interview.problem_changed", iv.id, {"problem": problem_id})
    return p


def save_code(db: Session, iv: Interview, code: str, language: str) -> bool:
    """Store the latest editor text; keep a replay snapshot every few seconds. Returns False if rejected."""
    if iv.status != "live" or len(code.encode()) > MAX_CODE_BYTES or language not in languages.LANGUAGES:
        return False
    if language != iv.language:
        iv.language = language
    iv.code = code
    snapshot(db, iv)
    return True


def snapshot(db: Session, iv: Interview, force: bool = False) -> None:
    last = db.execute(select(CodeSnapshot).where(CodeSnapshot.interview_id == iv.id)
                      .order_by(CodeSnapshot.id.desc()).limit(1)).scalar_one_or_none()
    if last and last.code == iv.code and last.problem_id == iv.problem_id:
        return
    if not force and last and (now() - last.at).total_seconds() < SNAPSHOT_EVERY_SECONDS:
        return
    db.add(CodeSnapshot(interview_id=iv.id, problem_id=iv.problem_id, language=iv.language, code=iv.code,
                        at=now()))


def queue_run(db: Session, iv: Interview | None, problem_id: str, code: str, language: str, kind: str,
              custom_input: str | None, actor: str) -> Submission:
    if kind not in ("run", "submit", "custom"):
        raise HTTPException(422, "kind must be run, submit or custom")
    check_language(language)
    if len(code.encode()) > MAX_CODE_BYTES:
        raise HTTPException(413, "Code is larger than 64 KB")
    if kind == "custom" and len((custom_input or "").encode()) > MAX_CUSTOM_INPUT:
        raise HTTPException(413, "Custom input is larger than 64 KB")
    if iv is not None:
        if iv.status != "live":
            raise HTTPException(409, "The interview isn't running")
        busy = db.execute(select(func.count()).select_from(Submission).where(
            Submission.interview_id == iv.id, Submission.status.in_(("queued", "running")))).scalar_one()
        if busy >= settings.max_queued_per_interview:
            raise HTTPException(429, "Please wait for your earlier runs to finish")
        iv.code, iv.language = code, language
        snapshot(db, iv, force=True)
    sub = queue.enqueue(db, Submission(interview_id=iv.id if iv else None, problem_id=problem_id, language=language,
                                       code=code, kind=kind, custom_input=custom_input if kind == "custom" else None,
                                       queued_at=now()))
    audit.record(db, actor, f"code.{kind}", iv.id if iv else problem_id, {"submission": sub.id, "language": language})
    return sub
