"""Routes for interviewers and admins: sign-in, problems, interviews, notes, evaluation, copilot, system status."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...config import settings
from ...copilot import service as copilot
from ...db.models import AuditLog, CodeSnapshot, Evaluation, Interview, Note, Problem, Submission, TestCaseRow, User
from ...db.session import get_db
from ...jobs import queue
from ...rooms.hub import hub
from ...sandbox import backends, languages
from ...security.auth import create_token, current_user, require, verify_password
from ...services import audit, feedback as feedback_svc, interviews as svc, problems as problem_svc, views
from ...services.views import now

router = APIRouter(prefix="/api")
STAFF = require("interviewer", "admin")


# --- auth ---------------------------------------------------------------------------------------------------
class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)) -> dict:
    user = db.execute(select(User).where(func.lower(User.email) == body.email.strip().lower())).scalar_one_or_none()
    if not user or not user.active or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    audit.record(db, user.id, "user.login")
    db.commit()
    return {"token": create_token(user), "user": {"id": user.id, "name": user.name, "role": user.role}}


@router.get("/auth/me")
def me(user: User = Depends(current_user)) -> dict:
    return {"id": user.id, "name": user.name, "role": user.role, "email": user.email}


@router.get("/config")
def config() -> dict:
    return {"demo_mode": settings.demo_mode, "llm_mode": settings.llm_mode, "sandbox": settings.sandbox,
            "languages": [{"key": l.key, "label": l.label} for l in languages.LANGUAGES.values()],
            "demo_logins": [{"role": "interviewer", "email": "interviewer@demo.dev"},
                            {"role": "admin", "email": "admin@demo.dev"}] if settings.demo_mode else [],
            "demo_candidate_link": "/join/demo-candidate-link" if settings.demo_mode else None}


# --- problems -----------------------------------------------------------------------------------------------
def _tests(db: Session, problem_id: str) -> list[TestCaseRow]:
    return db.execute(select(TestCaseRow).where(TestCaseRow.problem_id == problem_id)
                      .order_by(TestCaseRow.idx)).scalars().all()


def problem_list(db: Session, drafts_of: User | None = None) -> list[dict]:
    counts: dict[str, tuple[int, int]] = {}
    for pid, hidden in db.execute(select(TestCaseRow.problem_id, TestCaseRow.hidden)).all():
        n, h = counts.get(pid, (0, 0))
        counts[pid] = (n + 1, h + int(hidden))
    order = {"easy": 0, "medium": 1, "hard": 2}
    probs = [p for p in db.execute(select(Problem)).scalars()
             if p.ready or (drafts_of and (drafts_of.role == "admin" or p.created_by == drafts_of.id))]
    return [views.problem_row(p, *counts.get(p.id, (0, 0)))
            for p in sorted(probs, key=lambda p: (order.get(p.difficulty, 3), p.title))]


@router.get("/problems")
def list_problems(drafts: bool = False, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> list[dict]:
    return problem_list(db, user if drafts else None)


class TestIn(BaseModel):
    input: str = Field("", max_length=65_536)
    expected: str = Field(min_length=1, max_length=65_536)
    label: str = Field("", max_length=80)

    @field_validator("input", "expected", "label")
    @classmethod
    def no_nul(cls, v: str) -> str:
        if "\x00" in v:
            raise ValueError("Tests can't contain NUL characters")
        return v


class SolutionIn(BaseModel):
    language: str
    code: str = Field(max_length=60_000)


class ProblemIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    statement: str = Field(min_length=10, max_length=10_000)
    difficulty: Literal["easy", "medium", "hard"] = "easy"
    tags: list[str] = Field(default_factory=list, max_length=8)
    examples: list[TestIn] = Field(min_length=1, max_length=5)
    hidden: list[TestIn] = Field(default_factory=list, max_length=25)
    starter_code: dict[str, str] = Field(default_factory=dict)
    follow_ups: list[str] = Field(default_factory=list, max_length=10)
    expected_complexity: str = Field("", max_length=120)
    time_limit_ms: int = Field(2000, ge=500, le=5000)
    solution: Optional[SolutionIn] = None


def _saved(db: Session, p: Problem) -> dict:
    db.commit()
    return views.problem(p, _tests(db, p.id), for_candidate=False)


@router.post("/problems")
def create_problem(body: ProblemIn, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    """Write your own problem. With a solution, it's a draft until the solution passes every test."""
    return _saved(db, problem_svc.save(db, user, body))


@router.put("/problems/{problem_id}")
def update_problem(problem_id: str, body: ProblemIn, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    return _saved(db, problem_svc.save(db, user, body, problem_id))


@router.post("/problems/{problem_id}/publish")
def publish_problem(problem_id: str, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    return _saved(db, problem_svc.publish(db, user, problem_id))


@router.delete("/problems/{problem_id}")
def delete_problem(problem_id: str, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    problem_svc.remove(db, user, problem_id)
    db.commit()
    return {"deleted": problem_id}


@router.get("/problems/{problem_id}")
def get_problem(problem_id: str, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    p = db.get(Problem, problem_id)
    if not p or (not p.ready and user.role != "admin" and p.created_by != user.id):
        raise HTTPException(404, "Problem not found")
    return views.problem(p, _tests(db, problem_id), for_candidate=False)


class TryIn(BaseModel):
    code: str = Field(max_length=70_000)
    language: str
    kind: Literal["run", "submit", "custom"] = "run"
    custom_input: Optional[str] = None


@router.post("/problems/{problem_id}/try")
def try_problem(problem_id: str, body: TryIn, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    """Interviewers can try a problem themselves (not tied to an interview)."""
    if not db.get(Problem, problem_id):
        raise HTTPException(404, "Problem not found")
    sub = svc.queue_run(db, None, problem_id, body.code, body.language, body.kind, body.custom_input, user.id)
    db.commit()
    return views.submission(sub, for_candidate=False)


@router.get("/submissions/{sub_id}")
def get_submission(sub_id: int, db: Session = Depends(get_db), _: User = Depends(STAFF)) -> dict:
    s = db.get(Submission, sub_id)
    if not s:
        raise HTTPException(404, "Submission not found")
    return views.submission(s, for_candidate=False)


# --- interviews ---------------------------------------------------------------------------------------------
class InterviewIn(BaseModel):
    title: str = Field("Technical interview", max_length=160)
    candidate_name: str = Field(min_length=1, max_length=120)
    candidate_email: str = Field("", max_length=200)
    problem_id: str
    language: str = "python"
    duration_min: int = 45
    job_description: str = Field("", max_length=8000)
    plan: Optional[dict] = None


def _interview(db: Session, interview_id: str, user: User) -> Interview:
    iv = db.get(Interview, interview_id)
    if not iv or (user.role != "admin" and iv.interviewer_id != user.id):
        raise HTTPException(404, "Interview not found")
    return iv


def _link(token: str) -> str:
    return f"{settings.public_url}/join/{token}"


@router.get("/interviews")
def list_interviews(status: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> list[dict]:
    stmt = select(Interview).order_by(Interview.created_at.desc())
    if user.role != "admin":
        stmt = stmt.where(Interview.interviewer_id == user.id)
    if status:
        stmt = stmt.where(Interview.status == status)
    titles = dict(db.execute(select(Problem.id, Problem.title)).all())
    users = {u.id: u for u in db.execute(select(User)).scalars()}
    return [views.interview_row(iv, users.get(iv.interviewer_id), titles.get(iv.problem_id, iv.problem_id))
            for iv in db.execute(stmt).scalars()]


@router.post("/interviews")
def create_interview(body: InterviewIn, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    iv, token = svc.create(db, user, body.title, body.candidate_name, body.candidate_email, body.problem_id,
                           body.language, body.duration_min, body.job_description, body.plan)
    db.commit()
    return {"id": iv.id, "invite_link": _link(token),
            "note": "Send this link to the candidate. It's shown only now; you can make a new one later."}


@router.post("/interviews/{interview_id}/link")
def reset_link(interview_id: str, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    iv = _interview(db, interview_id, user)
    if iv.status in ("completed", "cancelled"):
        raise HTTPException(409, "Interview has ended")
    token = svc.new_link(db, user, iv)
    db.commit()
    return {"invite_link": _link(token)}


def interview_detail(db: Session, iv: Interview) -> dict:
    p = db.get(Problem, iv.problem_id)
    subs = db.execute(select(Submission).where(Submission.interview_id == iv.id).order_by(Submission.id)).scalars().all()
    notes = db.execute(select(Note).where(Note.interview_id == iv.id).order_by(Note.id)).scalars().all()
    ev = db.get(Evaluation, iv.id)
    users = {u.id: u.name for u in db.execute(select(User)).scalars()}
    snaps = db.execute(select(func.count()).select_from(CodeSnapshot).where(CodeSnapshot.interview_id == iv.id)).scalar_one()
    return {
        **views.interview_row(iv, db.get(User, iv.interviewer_id), p.title),
        "job_description": iv.job_description, "plan": iv.plan, "code": iv.code,
        "problem": views.problem(p, _tests(db, p.id), for_candidate=False),
        "submissions": [views.submission(s, for_candidate=False) for s in subs],
        "notes": [{"id": n.id, "kind": n.kind, "text": n.text, "at": n.at.isoformat(),
                   "author": "Candidate" if n.author == "candidate" else users.get(n.author, n.author)} for n in notes],
        "evaluation": None if not ev else {"scores": ev.scores, "decision": ev.decision, "comment": ev.comment,
                                           "evidence": ev.evidence, "decided_by": users.get(ev.decided_by),
                                           "decided_at": ev.decided_at.isoformat() if ev.decided_at else None},
        "snapshots": snaps, "presence": hub.online(iv.id),
    }


@router.get("/interviews/{interview_id}")
def get_interview(interview_id: str, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    return interview_detail(db, _interview(db, interview_id, user))


@router.post("/interviews/{interview_id}/start")
async def start_interview(interview_id: str, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    iv = _interview(db, interview_id, user)
    if iv.status != "scheduled":
        raise HTTPException(409, f"Interview is {iv.status}")
    svc.start(db, iv, user.id)
    db.commit()
    await hub.broadcast(iv.id, {"type": "status", "status": iv.status, "ends_at": views.ends_at(iv)})
    return interview_detail(db, iv)


@router.post("/interviews/{interview_id}/end")
async def end_interview(interview_id: str, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    iv = _interview(db, interview_id, user)
    svc.end(db, iv, user)
    db.commit()
    await hub.broadcast(iv.id, {"type": "status", "status": iv.status, "ends_at": None})
    return interview_detail(db, iv)


class ProblemSwitch(BaseModel):
    problem_id: str


@router.post("/interviews/{interview_id}/problem")
async def switch_problem(interview_id: str, body: ProblemSwitch, db: Session = Depends(get_db),
                         user: User = Depends(STAFF)) -> dict:
    iv = _interview(db, interview_id, user)
    p = svc.change_problem(db, iv, user, body.problem_id)
    db.commit()
    await hub.broadcast(iv.id, {"type": "problem", "problem": views.problem(p, _tests(db, p.id), for_candidate=True),
                                "code": iv.code, "language": iv.language})
    return interview_detail(db, iv)


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    kind: Literal["note", "message"] = "note"


@router.post("/interviews/{interview_id}/notes")
async def add_note(interview_id: str, body: NoteIn, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    """kind=note: private, never sent to the candidate. kind=message: shown to the candidate in the room."""
    iv = _interview(db, interview_id, user)
    n = Note(interview_id=iv.id, author=user.id, kind=body.kind, text=body.text.strip(), at=now())
    db.add(n)
    db.commit()
    item = {"id": n.id, "kind": n.kind, "text": n.text, "at": n.at.isoformat(), "author": user.name}
    if body.kind == "message":
        await hub.broadcast(iv.id, {"type": "message", "message": item})
    else:
        await hub.broadcast(iv.id, {"type": "note", "note": item}, roles=("interviewer",))
    return item


@router.get("/interviews/{interview_id}/replay")
def replay(interview_id: str, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    iv = _interview(db, interview_id, user)
    snaps = db.execute(select(CodeSnapshot).where(CodeSnapshot.interview_id == iv.id).order_by(CodeSnapshot.id)).scalars().all()
    subs = db.execute(select(Submission).where(Submission.interview_id == iv.id).order_by(Submission.id)).scalars().all()
    return {"snapshots": [{"at": s.at.isoformat(), "problem_id": s.problem_id, "language": s.language, "code": s.code}
                          for s in snaps],
            "events": [{"at": s.queued_at.isoformat(), "kind": s.kind, "verdict": s.verdict, "passed": s.passed,
                        "total": s.total, "id": s.id} for s in subs]}


# --- copilot ------------------------------------------------------------------------------------------------
class PlanIn(BaseModel):
    job_description: str = Field(min_length=20, max_length=8000)


@router.post("/copilot/plan")
def copilot_plan(body: PlanIn, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    out = copilot.plan(body.job_description, problem_list(db))
    audit.record(db, user.id, "copilot.plan", "", {"mode": out["mode"]})
    db.commit()
    return out


def _harder(db: Session, p: Problem) -> list[dict]:
    order = {"easy": 0, "medium": 1, "hard": 2}
    others = [q for q in problem_list(db) if q["id"] != p.id]
    shared = lambda q: len(set(q["tags"]) & set(p.tags))  # noqa: E731
    return sorted([q for q in others if order[q["difficulty"]] >= order[p.difficulty]],
                  key=lambda q: (-shared(q), order[q["difficulty"]] - order[p.difficulty] != 1, q["title"]))


@router.post("/interviews/{interview_id}/copilot/follow-ups")
def copilot_follow_ups(interview_id: str, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    iv = _interview(db, interview_id, user)
    p = db.get(Problem, iv.problem_id)
    subs = db.execute(select(Submission).where(Submission.interview_id == iv.id,
                                               Submission.problem_id == p.id).order_by(Submission.id)).scalars().all()
    out = copilot.follow_ups(views.problem(p, _tests(db, p.id), for_candidate=False), iv.code, iv.language,
                             [views.submission(s, for_candidate=False) for s in subs], _harder(db, p))
    audit.record(db, user.id, "copilot.follow_ups", iv.id, {"mode": out["mode"]})
    db.commit()
    return out


@router.post("/interviews/{interview_id}/copilot/summary")
def copilot_summary(interview_id: str, db: Session = Depends(get_db), user: User = Depends(STAFF)) -> dict:
    iv = _interview(db, interview_id, user)
    d = interview_detail(db, iv)
    probs = {p.id: {"title": p.title, "expected_complexity": p.expected_complexity}
             for p in db.execute(select(Problem)).scalars()}
    out = copilot.summary(d, probs, d["submissions"], d["notes"], iv.code, iv.language, d["snapshots"])
    ev = db.get(Evaluation, iv.id) or Evaluation(interview_id=iv.id, scores={})
    ev.evidence = out
    db.merge(ev)
    audit.record(db, user.id, "copilot.summary", iv.id, {"mode": out["mode"]})
    db.commit()
    return out


RUBRIC_AREAS = ["Problem solving", "Code quality", "Testing and debugging", "Communication"]


class EvaluationIn(BaseModel):
    scores: dict[str, int]                       # area -> 1..4
    decision: Literal["strong_yes", "yes", "no", "strong_no"]
    comment: str = Field("", max_length=4000)


@router.put("/interviews/{interview_id}/evaluation")
def save_evaluation(interview_id: str, body: EvaluationIn, db: Session = Depends(get_db),
                    user: User = Depends(STAFF)) -> dict:
    """The decision is the interviewer's: recorded under their name, with the AI evidence kept separately."""
    iv = _interview(db, interview_id, user)
    if iv.status != "completed":
        raise HTTPException(409, "End the interview before recording a decision")
    if set(body.scores) != set(RUBRIC_AREAS) or any(not 1 <= v <= 4 for v in body.scores.values()):
        raise HTTPException(422, f"Score each area from 1 to 4: {', '.join(RUBRIC_AREAS)}")
    ev = db.get(Evaluation, iv.id) or Evaluation(interview_id=iv.id)
    ev.scores, ev.decision, ev.comment = body.scores, body.decision, body.comment
    ev.decided_by, ev.decided_at = user.id, now()
    db.merge(ev)
    audit.record(db, user.id, "evaluation.saved", iv.id, {"decision": body.decision})
    db.commit()
    return interview_detail(db, iv)["evaluation"]


Point = Annotated[str, Field(max_length=500)]


class FeedbackIn(BaseModel):
    message: str = Field("", max_length=2000)
    went_well: list[Point] = Field(default_factory=list, max_length=20)
    improve: list[Point] = Field(default_factory=list, max_length=20)
    learn: list[Point] = Field(default_factory=list, max_length=20)
    share: bool = False


@router.get("/interviews/{interview_id}/feedback")
def get_feedback(interview_id: str, fresh: bool = False, db: Session = Depends(get_db),
                 user: User = Depends(STAFF)) -> dict:
    """The saved report, or a draft written from the test results. fresh=true always returns a new draft."""
    iv = _interview(db, interview_id, user)
    if iv.status != "completed":
        raise HTTPException(409, "End the interview before writing feedback")
    out = feedback_svc.staff_view(db, iv)
    return {**out, "content": feedback_svc.draft(db, iv)} if fresh else out


@router.put("/interviews/{interview_id}/feedback")
def save_feedback(interview_id: str, body: FeedbackIn, db: Session = Depends(get_db),
                  user: User = Depends(STAFF)) -> dict:
    """Save the report. The candidate can read it only when share is true; share=false takes it back."""
    iv = _interview(db, interview_id, user)
    feedback_svc.save(db, iv, user, body.model_dump(exclude={"share"}), body.share)
    db.commit()
    return feedback_svc.staff_view(db, iv)


# --- system -------------------------------------------------------------------------------------------------
def _pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    values = sorted(values)
    return round(values[min(len(values) - 1, int(round(p / 100 * (len(values) - 1))))], 1)


@router.get("/system")
def system(minutes: int = Query(60, le=1440), db: Session = Depends(get_db), _: User = Depends(STAFF)) -> dict:
    since = now() - timedelta(minutes=minutes)
    rows = db.execute(select(Submission.queued_at, Submission.started_at, Submission.finished_at, Submission.worker,
                             Submission.verdict)
                      .where(Submission.finished_at >= since, Submission.started_at.isnot(None),
                             Submission.kind != "bench")).all()          # stress-test jobs are reported separately
    wait = [(s - q).total_seconds() * 1000 for q, s, f, w, v in rows]
    run = [(f - s).total_seconds() * 1000 for q, s, f, w, v in rows]
    total = [(f - q).total_seconds() * 1000 for q, s, f, w, v in rows]
    verdicts: dict[str, int] = {}
    for *_, v in rows:
        verdicts[v or "none"] = verdicts.get(v or "none", 0) + 1
    return {"queue": queue.depth(db), "sandbox": backends.status(), "window_minutes": minutes,
            "finished": len(rows), "workers_seen": len({r[3] for r in rows}),
            "wait_ms": {"p50": _pct(wait, 50), "p95": _pct(wait, 95)},
            "run_ms": {"p50": _pct(run, 50), "p95": _pct(run, 95)},
            "total_ms": {"p50": _pct(total, 50), "p95": _pct(total, 95)}, "verdicts": verdicts,
            "llm_mode": settings.llm_mode}


@router.get("/audit")
def audit_log(limit: int = Query(200, le=1000), db: Session = Depends(get_db), _: User = Depends(require("admin"))) -> list[dict]:
    return [{"id": a.id, "at": a.at.isoformat(), "actor": a.actor, "action": a.action, "entity_id": a.entity_id,
             "details": a.details} for a in db.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).scalars()]
