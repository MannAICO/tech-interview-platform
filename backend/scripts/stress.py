"""Stress test: queue a burst of submissions at once, let N workers drain the queue, and measure.

    python -m scripts.stress --count 1000 --workers 2

Checks that every job ran exactly once (no job lost, none run twice) and reports throughput and latency percentiles.
The mix is mostly correct solutions, plus wrong answers, crashes and infinite loops (the slow, expensive case).
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import platform
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("EMBEDDED_WORKER", "false")

from sqlalchemy import delete, func, select  # noqa: E402

from app.config import settings  # noqa: E402
from app.db.models import Submission  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.jobs import queue  # noqa: E402

SOL = ROOT / "app" / "problems" / "solutions"
PROBLEMS = ["two-sum", "valid-parentheses", "find-duplicate", "longest-unique-substring", "merge-intervals",
            "top-k-frequent", "number-of-islands"]
MIX = [("correct", 0.70), ("wrong_answer", 0.18), ("crash", 0.10), ("infinite_loop", 0.02)]
BROKEN = {
    "wrong_answer": {"python": "print(0)", "javascript": "console.log(0)"},
    "crash": {"python": "raise RuntimeError('boom')", "javascript": "throw new Error('boom')"},
    "infinite_loop": {"python": "while True:\n    pass", "javascript": "while (true) {}"},
}


def make_jobs(n: int, rng: random.Random) -> list[dict]:
    jobs = []
    for _ in range(n):
        pid, lang = rng.choice(PROBLEMS), rng.choice(["python", "javascript"])
        kind = rng.choices([m for m, _ in MIX], [w for _, w in MIX])[0]
        code = (SOL / f"{pid}.{'py' if lang == 'python' else 'js'}").read_text() if kind == "correct" \
            else BROKEN[kind][lang]
        jobs.append({"problem_id": pid, "language": lang, "code": code, "expect": kind})
    return jobs


def pct(values: list[float], p: float) -> float:
    v = sorted(values)
    return round(v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))], 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--out", default=str(ROOT.parent / "docs" / "benchmark.json"))
    args = ap.parse_args()
    rng = random.Random(7)
    jobs = make_jobs(args.count, rng)

    with session_scope() as db:                                  # clean slate for benchmark rows
        db.execute(delete(Submission).where(Submission.kind == "bench"))
    print(f"Queuing {args.count} submissions in one burst...")
    t_queue = time.time()
    expect: dict[int, str] = {}
    with session_scope() as db:
        subs = [Submission(problem_id=j["problem_id"], language=j["language"], code=j["code"], kind="bench",
                           queued_at=queue.now()) for j in jobs]
        db.add_all(subs)
        db.flush()
        expect = {s.id: j["expect"] for s, j in zip(subs, jobs)}
    print(f"  queued in {time.time() - t_queue:.1f}s. Starting {args.workers} workers (sandbox={settings.sandbox}).")

    from app.jobs.worker import run_worker
    ctx = mp.get_context("spawn")
    procs = [ctx.Process(target=run_worker, args=(i,), daemon=True) for i in range(args.workers)]
    t0 = time.time()
    for p in procs:
        p.start()
    while True:
        with session_scope() as db:
            left = db.execute(select(func.count()).select_from(Submission).where(
                Submission.kind == "bench", Submission.status.in_(("queued", "running")))).scalar_one()
        if left == 0:
            break
        print(f"  {args.count - left}/{args.count} done, {time.time() - t0:.0f}s", end="\r")
        time.sleep(1)
    wall = time.time() - t0
    for p in procs:
        p.terminate()

    with session_scope() as db:
        rows = db.execute(select(Submission).where(Submission.kind == "bench")).scalars().all()
        data = [(expect[s.id], s.verdict, s.status, s.attempts, s.worker, s.queued_at, s.started_at, s.finished_at)
                for s in rows]
    wait = [(st - q).total_seconds() * 1000 for *_, q, st, f in data]
    run = [(f - st).total_seconds() * 1000 for *_, q, st, f in data]
    expected = {"correct": "accepted", "wrong_answer": "wrong_answer", "crash": "runtime_error",
                "infinite_loop": "time_limit"}
    wrong_verdict = [(m, v) for m, v, *_ in data if expected[m] != v]
    result = {
        "submissions": len(data), "workers": args.workers, "sandbox": settings.sandbox,
        "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPU cores",
        "drain_seconds": round(wall, 1), "throughput_per_second": round(len(data) / wall, 2),
        "queue_wait_ms": {"p50": pct(wait, 50), "p95": pct(wait, 95), "max": round(max(wait), 1)},
        "run_ms": {"p50": pct(run, 50), "p95": pct(run, 95), "max": round(max(run), 1)},
        "ran_exactly_once": all(d[3] == 1 for d in data),
        "all_finished": all(s == "done" for _, _, s, *_ in data),
        "unexpected_verdicts": len(wrong_verdict),
        "mix": {m: sum(1 for d in data if d[0] == m) for m, _ in MIX},
        "per_worker": {w: sum(1 for d in data if d[4] == w) for w in sorted({d[4] for d in data})},
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=2))
    print("\n" + json.dumps(result, indent=2))
    if wrong_verdict:
        print("unexpected:", wrong_verdict[:10])


if __name__ == "__main__":
    main()
