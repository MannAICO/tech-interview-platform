"""The queue: no job is taken twice, a crashed worker's job is retried, and endless retries are stopped."""

from datetime import timedelta

from sqlalchemy import delete

from app.db.models import Submission
from app.db.session import SessionLocal, session_scope
from app.jobs import queue


def _jobs(n):
    with session_scope() as db:
        db.execute(delete(Submission).where(Submission.status.in_(("queued", "running"))))
        subs = [Submission(problem_id="two-sum", language="python", code="print(1)", kind="run",
                           queued_at=queue.now()) for _ in range(n)]
        db.add_all(subs)
        db.flush()
        return [s.id for s in subs]


def test_two_workers_never_claim_the_same_job():
    ids = _jobs(2)
    a, b = SessionLocal(), SessionLocal()
    try:
        # worker A takes a lock but hasn't committed yet; worker B must skip that row, not wait for it
        from sqlalchemy import select
        locked = a.execute(select(Submission).where(Submission.id == ids[0]).with_for_update()).scalar_one()
        got_b = queue.claim(b, "B")
        assert got_b is not None and got_b.id == ids[1]
        a.rollback()
        got_a = queue.claim(a, "A")
        assert got_a.id == ids[0] and locked.id == ids[0]
        assert queue.claim(SessionLocal(), "C") is None
    finally:
        a.close()
        b.close()


def test_job_of_a_dead_worker_is_retried_then_failed():
    (sid,) = _jobs(1)
    with session_scope() as db:
        s = db.get(Submission, sid)
        s.status, s.attempts, s.started_at = "running", 1, queue.now() - timedelta(seconds=queue.LEASE_SECONDS + 5)
    db = SessionLocal()
    got = queue.claim(db, "rescuer")
    assert got.id == sid and got.attempts == 2
    db.close()
    with session_scope() as db:
        s = db.get(Submission, sid)
        s.attempts, s.started_at = queue.MAX_ATTEMPTS, queue.now() - timedelta(seconds=queue.LEASE_SECONDS + 5)
    db = SessionLocal()
    assert queue.claim(db, "x") is None
    assert queue.fail_exhausted(db) == 1
    db.close()
    with session_scope() as db:
        assert db.get(Submission, sid).status == "failed"
