"""The candidate's feedback report.

The draft is written by rules from the candidate's own test results. It never uses the interviewer's private notes,
scores or decision, and never names a hidden test. Nothing reaches the candidate until the interviewer shares it.
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Feedback, Interview, Problem, Submission, User
from ..security.auth import hash_invite
from . import audit
from .views import now

LINK_DAYS = 90
TOPICS = {
    "hash-map": "Hash maps (dictionaries): finding a value quickly without searching the whole list",
    "hash-set": "Sets: checking quickly whether you have seen a value before",
    "arrays": "Working with lists: going through them once instead of many times",
    "strings": "Working with text: splitting, joining and scanning it",
    "stack": "Stacks: last in, first out",
    "sorting": "Sorting first to make a problem simpler",
    "intervals": "Interval problems: sorting by start and merging overlaps",
    "heap": "Heaps: getting the largest or smallest items quickly",
    "graphs": "Graphs: visiting connected items once",
    "bfs": "Breadth-first search",
    "dfs": "Depth-first search",
    "grid": "Grid problems: moving between neighbouring cells",
    "sliding-window": "Sliding window: moving a range across a list",
    "two-pointers": "Two pointers: walking a list from two places at once",
}
PROBLEMS = {     # verdict -> what to tell the candidate
    "time_limit": "it was too slow on {n}. Look for work your code repeats",
    "wrong_answer": "it printed the wrong answer on {n}. Try unusual inputs, such as very small or repeated values",
    "runtime_error": "it stopped with an error on {n}. Read the error message, then try the input that causes it",
    "memory_limit": "it used too much memory on {n}. Look for data you store but don't need",
    "output_limit": "it printed too much on {n}. Check for a loop that doesn't stop, or leftover print lines",
}


def _tests(n: int) -> str:
    return "1 test" if n == 1 else f"{n} tests"


def draft(db: Session, iv: Interview) -> dict:
    subs = db.execute(select(Submission).where(Submission.interview_id == iv.id, Submission.status == "done",
                                               Submission.verdict != "system_error").order_by(Submission.id)).scalars().all()
    submits = [s for s in subs if s.kind == "submit"]
    well: list[str] = []
    improve: list[str] = []
    learn: list[str] = []
    seen = list(dict.fromkeys(s.problem_id for s in subs))
    for pid in seen:
        p = db.get(Problem, pid)
        mine = [s for s in submits if s.problem_id == pid]
        if not mine:
            improve.append(f"{p.title}: you ran your code but didn't submit it. Submitting runs all the tests.")
            continue
        best = max(mine, key=lambda s: (s.passed or 0, s.id))
        if best.verdict == "accepted":
            well.append(f"{p.title}: your code gave the right answer on all {_tests(best.total)}.")
        elif best.passed:
            well.append(f"{p.title}: your code gave the right answer on {best.passed} of {_tests(best.total)}.")
        if (best.passed or 0) > (mine[0].passed or 0) and best.code.strip() != mine[0].code.strip():
            well.append(f"{p.title}: you improved your code, from {mine[0].passed or 0} to {best.passed} tests passed.")
        if best.verdict != "accepted":
            counts: dict[str, int] = {}
            for r in best.results or []:
                counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
            improve += [f"{p.title}: {text.format(n=_tests(counts[v]))}." for v, text in PROBLEMS.items() if counts.get(v)]
            learn += [TOPICS[t] for t in p.tags if t in TOPICS]
            if counts.get("time_limit"):
                learn.append("Big O: estimating how much slower code gets as the input grows")
    if any(s.kind == "custom" for s in subs):
        well.append("You tested your code with your own input, which is a good habit.")
    elif subs:
        improve.append("Try your own inputs before you submit. It helps you find mistakes early.")
    if not subs:
        improve.append("No code was run in this interview. Running a simple version early helps, even if it isn't finished.")
    if submits and not learn:
        learn.append("Try a harder problem on the same topic, and practise explaining your solution out loud")
    return {"message": f"Hi {iv.candidate_name.split()[0]}, thank you for your time. Here is how the coding part went.",
            "went_well": well, "improve": improve, "learn": list(dict.fromkeys(learn))[:4]}


def staff_view(db: Session, iv: Interview) -> dict:
    fb = db.get(Feedback, iv.id)
    sharer = db.get(User, fb.shared_by) if fb and fb.shared_by else None
    return {"content": fb.content if fb else draft(db, iv), "saved": fb is not None,
            "shared_at": fb.shared_at.isoformat() if fb and fb.shared_at else None,
            "shared_by": sharer.name if sharer else None}


def save(db: Session, iv: Interview, user: User, content: dict, share: bool) -> None:
    if iv.status != "completed":
        raise HTTPException(409, "End the interview before writing feedback")
    lists = {k: [x.strip() for x in content[k] if x.strip()] for k in ("went_well", "improve", "learn")}
    if share and not any(lists.values()):
        raise HTTPException(422, "Write at least one point before sharing")
    fb = db.get(Feedback, iv.id)
    if not fb:
        fb = Feedback(interview_id=iv.id)
        db.add(fb)
    fb.content, fb.updated_at = {"message": content["message"].strip(), **lists}, now()
    fb.shared_at, fb.shared_by = (now(), user.id) if share else (None, None)
    if share:       # the candidate reads it at the invite link they already have
        iv.invite_expires_at = max(iv.invite_expires_at, now() + timedelta(days=LINK_DAYS))
    audit.record(db, user.id, "feedback.shared" if share else "feedback.saved", iv.id)


def candidate_view(db: Session, token: str) -> dict:
    iv = db.execute(select(Interview).where(Interview.invite_hash == hash_invite(token or ""))).scalar_one_or_none()
    if not iv or iv.status != "completed" or iv.invite_expires_at < now():
        raise HTTPException(404, "No feedback at this link")
    fb = db.get(Feedback, iv.id)
    shared = bool(fb and fb.shared_at)
    return {"ready": shared, "title": iv.title, "content": fb.content if shared else None}
