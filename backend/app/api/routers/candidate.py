"""Routes for the candidate, who signs in with nothing but their invite link token."""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db.models import Note, Problem, Submission, TestCaseRow
from ...db.session import get_db
from ...rooms.hub import hub
from ...security.auth import interview_for_invite
from ...services import audit, feedback as feedback_svc, interviews as svc, views
from ...services.views import now

router = APIRouter(prefix="/api/candidate")


def candidate_view(db: Session, iv) -> dict:
    p = db.get(Problem, iv.problem_id)
    tests = db.execute(select(TestCaseRow).where(TestCaseRow.problem_id == p.id).order_by(TestCaseRow.idx)).scalars().all()
    msgs = db.execute(select(Note).where(Note.interview_id == iv.id, Note.kind == "message").order_by(Note.id)).scalars().all()
    subs = db.execute(select(Submission).where(Submission.interview_id == iv.id).order_by(Submission.id)).scalars().all()
    return {"id": iv.id, "title": iv.title, "candidate_name": iv.candidate_name, "status": iv.status,
            "language": iv.language, "code": iv.code, "duration_min": iv.duration_min,
            "started_at": iv.started_at.isoformat() if iv.started_at else None,
            "ends_at": views.ends_at(iv).isoformat() if views.ends_at(iv) else None,
            "problem": views.problem(p, tests, for_candidate=True),
            "messages": [{"id": m.id, "text": m.text, "at": m.at.isoformat(),
                          "from": "you" if m.author == "candidate" else "interviewer"} for m in msgs],
            "submissions": [views.submission(s, for_candidate=True) for s in subs]}


@router.get("/{token}")
def view(token: str, db: Session = Depends(get_db)) -> dict:
    return candidate_view(db, interview_for_invite(token, db))


@router.get("/{token}/feedback")
def feedback(token: str, db: Session = Depends(get_db)) -> dict:
    """After the interview, the same link shows the feedback, once the interviewer has shared it."""
    return feedback_svc.candidate_view(db, token)


class RunIn(BaseModel):
    code: str = Field(max_length=70_000)
    language: str
    kind: Literal["run", "submit", "custom"] = "run"
    custom_input: Optional[str] = None


@router.post("/{token}/run")
async def run(token: str, body: RunIn, db: Session = Depends(get_db)) -> dict:
    iv = interview_for_invite(token, db)
    started = iv.status == "scheduled" and svc.start(db, iv, "candidate")
    sub = svc.queue_run(db, iv, iv.problem_id, body.code, body.language, body.kind, body.custom_input, "candidate")
    db.commit()
    if started:
        await hub.broadcast(iv.id, {"type": "status", "status": "live", "ends_at": views.ends_at(iv)})
    queued = views.submission(sub, for_candidate=False)
    await hub.broadcast(iv.id, {"type": "submission", "submission": queued},
                        candidate_msg={"type": "submission", "submission": views.submission(sub, for_candidate=True)})
    return views.submission(sub, for_candidate=True)


@router.get("/{token}/submissions/{sub_id}")
def submission(token: str, sub_id: int, db: Session = Depends(get_db)) -> dict:
    iv = interview_for_invite(token, db)
    s = db.get(Submission, sub_id)
    if not s or s.interview_id != iv.id:
        raise HTTPException(404, "Not found")
    return views.submission(s, for_candidate=True)


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@router.post("/{token}/messages")
async def message(token: str, body: MessageIn, db: Session = Depends(get_db)) -> dict:
    iv = interview_for_invite(token, db)
    n = Note(interview_id=iv.id, author="candidate", kind="message", text=body.text.strip(), at=now())
    db.add(n)
    audit.record(db, "candidate", "message.sent", iv.id)
    db.commit()
    item = {"id": n.id, "kind": "message", "text": n.text, "at": n.at.isoformat(), "author": "Candidate"}
    await hub.broadcast(iv.id, {"type": "message", "message": item})
    return {"id": n.id, "text": n.text, "at": n.at.isoformat(), "from": "you"}
