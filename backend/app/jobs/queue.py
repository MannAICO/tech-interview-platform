"""A job queue on PostgreSQL. No extra service needed: workers claim jobs with SELECT ... FOR UPDATE SKIP LOCKED,
so two workers never take the same job and neither waits for the other. LISTEN/NOTIFY wakes idle workers at once.

A job whose worker died is picked up again after LEASE_SECONDS, at most MAX_ATTEMPTS times.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from ..db.models import Submission

NEW_JOB = "new_job"              # channel: a job was queued
JOB_DONE = "job_done"            # channel: a job finished (the API forwards it to the interview room)
LEASE_SECONDS = 90
MAX_ATTEMPTS = 3


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def notify(db: Session, channel: str, payload: dict) -> None:
    db.execute(text("SELECT pg_notify(:c, :p)"), {"c": channel, "p": json.dumps(payload)})


def enqueue(db: Session, sub: Submission) -> Submission:
    db.add(sub)
    db.flush()
    notify(db, NEW_JOB, {"id": sub.id})
    return sub


def claim(db: Session, worker: str) -> Submission | None:
    """Take the oldest queued job, or one whose worker disappeared. Commit straight after to release the row lock."""
    stale = now() - timedelta(seconds=LEASE_SECONDS)
    stmt = (select(Submission)
            .where((Submission.status == "queued") |
                   ((Submission.status == "running") & (Submission.started_at < stale)
                    & (Submission.attempts < MAX_ATTEMPTS)))
            .order_by(Submission.id).limit(1).with_for_update(skip_locked=True))
    sub = db.execute(stmt).scalar_one_or_none()
    if sub is None:
        return None
    sub.status, sub.started_at, sub.worker = "running", now(), worker
    sub.attempts += 1
    db.commit()
    return sub


def fail_exhausted(db: Session) -> int:
    """Jobs that crashed their worker MAX_ATTEMPTS times are marked failed instead of retried forever."""
    stale = now() - timedelta(seconds=LEASE_SECONDS)
    rows = db.execute(update(Submission).where(Submission.status == "running", Submission.started_at < stale,
                                               Submission.attempts >= MAX_ATTEMPTS)
                      .values(status="failed", verdict="system_error", finished_at=now(),
                              message="The job failed repeatedly and was stopped.")
                      .returning(Submission.id, Submission.interview_id)).all()
    for sid, iid in rows:
        notify(db, JOB_DONE, {"id": sid, "interview_id": iid})
    db.commit()
    return len(rows)


def depth(db: Session) -> dict:
    counts = dict(db.execute(select(Submission.status, func.count()).group_by(Submission.status)).all())
    return {"queued": counts.get("queued", 0), "running": counts.get("running", 0),
            "done": counts.get("done", 0), "failed": counts.get("failed", 0)}
