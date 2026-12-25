"""The worker: takes jobs from the queue and runs them in the sandbox. Candidate code never runs in the API process.

    python -m app.jobs.worker            # one worker process
    WORKERS=4 python -m app.jobs.worker  # four, side by side
"""

from __future__ import annotations

import logging
import multiprocessing as mp
import os
import select
import signal
import socket
import time

import psycopg
from sqlalchemy import select as sa_select

from ..config import settings
from ..db.models import Problem, Submission, TestCaseRow
from ..db.session import SessionLocal, session_scope
from ..sandbox import backends
from ..sandbox.runner import TestCase, protect_current_process
from . import queue

log = logging.getLogger("worker")
_stop = False


def tests_for(db, sub: Submission) -> list[TestCase]:
    if sub.kind == "custom":
        return [TestCase(sub.custom_input or "", None, False, "your input")]
    rows = db.execute(sa_select(TestCaseRow).where(TestCaseRow.problem_id == sub.problem_id)
                      .order_by(TestCaseRow.idx)).scalars().all()
    if sub.kind == "run":
        rows = [r for r in rows if not r.hidden]
    if sub.kind == "check":                # the author checking their own tests may see all output
        return [TestCase(r.input, r.expected, False, r.label) for r in rows]
    return [TestCase(r.input, r.expected, r.hidden, r.label) for r in rows]


def process_one(worker_id: str) -> bool:
    """Run one job if there is one. Returns False when the queue is empty."""
    db = SessionLocal()
    try:
        sub = queue.claim(db, worker_id)
        if sub is None:
            return False
        problem = db.get(Problem, sub.problem_id)
        tests = tests_for(db, sub)
        result = backends.run(sub.code, sub.language, tests, problem.time_limit_ms, problem.memory_mb)
        sub = db.get(Submission, sub.id)
        sub.status = "done" if result.verdict != "system_error" else "failed"
        sub.verdict, sub.passed, sub.total = result.verdict, result.passed, result.total
        sub.max_time_ms, sub.max_memory_kb = result.max_time_ms, result.max_memory_kb
        sub.results = [r.__dict__ for r in result.results]
        sub.message, sub.backend, sub.finished_at = result.message, settings.sandbox, queue.now()
        queue.notify(db, queue.JOB_DONE, {"id": sub.id, "interview_id": sub.interview_id})
        db.commit()
        return True
    except Exception:
        log.exception("job failed")
        db.rollback()
        time.sleep(1)
        return True
    finally:
        db.close()


def _listen_conn():
    url = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
    conn = psycopg.connect(url, autocommit=True)
    conn.execute(f"LISTEN {queue.NEW_JOB}")
    return conn


def run_worker(index: int = 0) -> None:
    protect_current_process()
    signal.signal(signal.SIGTERM, lambda *_: globals().__setitem__("_stop", True))
    worker_id = f"{socket.gethostname()[:20]}-{os.getpid()}-{index}"
    log.info("worker %s started (sandbox=%s)", worker_id, settings.sandbox)
    while not _stop:
        try:
            _work(worker_id)
        except Exception:                 # e.g. a hosted database went to sleep and dropped the connection
            log.exception("worker lost the database; reconnecting")
            time.sleep(2)


def _work(worker_id: str) -> None:
    last_sweep = 0.0
    with _listen_conn() as conn:
        while not _stop:
            if time.monotonic() - last_sweep > 30:
                with session_scope() as db:
                    queue.fail_exhausted(db)
                last_sweep = time.monotonic()
            if process_one(worker_id):
                continue
            # idle: sleep until a NOTIFY arrives (or 5 s, to pick up stale jobs)
            select.select([conn.fileno()], [], [], 5)
            for _ in conn.notifies(timeout=0):
                pass


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    n = max(1, settings.workers)
    if n == 1:
        run_worker(0)
        return
    procs = [mp.Process(target=run_worker, args=(i,), daemon=True) for i in range(n)]
    for p in procs:
        p.start()
    signal.signal(signal.SIGTERM, lambda *_: [p.terminate() for p in procs])
    for p in procs:
        p.join()


if __name__ == "__main__":
    main()
