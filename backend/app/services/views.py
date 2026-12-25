"""How records are shown to interviewers and to candidates. Candidates never see hidden-test inputs, expected
outputs, labels or program output, nor the interviewer's private notes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..db.models import Interview, Problem, Submission, TestCaseRow, User


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


def submission(s: Submission, for_candidate: bool) -> dict:
    results = []
    hidden_no = 0
    for r in s.results or []:
        r = dict(r)
        if r.get("hidden"):
            hidden_no += 1
            if for_candidate:
                r = {"index": r["index"], "verdict": r["verdict"], "time_ms": r["time_ms"], "hidden": True,
                     "label": f"Hidden test {hidden_no}"}
        results.append(r)
    out = {"id": s.id, "kind": s.kind, "language": s.language, "problem_id": s.problem_id, "status": s.status,
           "verdict": s.verdict, "passed": s.passed, "total": s.total, "max_time_ms": s.max_time_ms,
           "max_memory_kb": s.max_memory_kb, "results": results, "message": s.message,
           "queued_at": _iso(s.queued_at), "started_at": _iso(s.started_at), "finished_at": _iso(s.finished_at)}
    if not for_candidate:
        out.update({"code": s.code, "backend": s.backend, "worker": s.worker, "attempts": s.attempts,
                    "custom_input": s.custom_input})
    return out


def problem(p: Problem, tests: list[TestCaseRow], for_candidate: bool) -> dict:
    public = [{"label": t.label, "input": t.input, "expected": t.expected} for t in tests if not t.hidden]
    out = {"id": p.id, "title": p.title, "difficulty": p.difficulty, "tags": p.tags, "statement_md": p.statement_md,
           "starter_code": p.starter_code, "time_limit_ms": p.time_limit_ms, "memory_mb": p.memory_mb,
           "examples": public, "hidden_count": sum(t.hidden for t in tests)}
    if not for_candidate:
        out.update({"follow_ups": p.follow_ups, "expected_complexity": p.expected_complexity,
                    "hidden_labels": [t.label for t in tests if t.hidden], "custom": p.created_by is not None,
                    "ready": p.ready, "check_submission_id": p.check_submission_id})
        if p.created_by is not None:
            out["hidden_tests"] = [{"label": t.label, "input": t.input, "expected": t.expected} for t in tests if t.hidden]
    return out


def problem_row(p: Problem, test_count: int, hidden: int) -> dict:
    return {"id": p.id, "title": p.title, "difficulty": p.difficulty, "tags": p.tags,
            "tests": test_count, "hidden": hidden, "custom": p.created_by is not None, "ready": p.ready,
            "expected_complexity": p.expected_complexity}


def ends_at(iv: Interview) -> datetime | None:
    return iv.started_at + timedelta(minutes=iv.duration_min) if iv.started_at else None


def interview_row(iv: Interview, interviewer: User | None, problem_title: str) -> dict:
    return {"id": iv.id, "title": iv.title, "candidate_name": iv.candidate_name, "candidate_email": iv.candidate_email,
            "interviewer": interviewer.name if interviewer else None, "problem_id": iv.problem_id,
            "problem_title": problem_title, "language": iv.language, "status": iv.status,
            "duration_min": iv.duration_min, "created_at": _iso(iv.created_at), "started_at": _iso(iv.started_at),
            "ended_at": _iso(iv.ended_at), "ends_at": _iso(ends_at(iv))}


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
