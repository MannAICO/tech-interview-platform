"""WebSocket endpoint for the live room: /ws/interviews/{id}?token=<interviewer JWT>  or  ?invite=<candidate token>"""

from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from ...db.models import Interview
from ...db.session import SessionLocal
from ...rooms.hub import Member, hub
from ...security.auth import interview_for_invite, user_from_token
from ...services import interviews as svc, views

router = APIRouter()
MAX_MESSAGE = 80_000          # one code update can't be bigger than the code limit plus a little
MIN_INTERVAL = 0.1            # at most ~10 code updates a second per candidate


@router.websocket("/ws/interviews/{interview_id}")
async def room(ws: WebSocket, interview_id: str):
    token, invite = ws.query_params.get("token"), ws.query_params.get("invite")
    db = SessionLocal()
    try:
        if invite:
            iv = interview_for_invite(invite, db)
            if iv.id != interview_id:
                raise HTTPException(403, "Wrong interview")
            role, name = "candidate", iv.candidate_name
        elif token:
            user = user_from_token(token, db)
            iv = db.get(Interview, interview_id)
            if not iv or (user.role != "admin" and iv.interviewer_id != user.id):
                raise HTTPException(404, "Interview not found")
            role, name = "interviewer", user.name
        else:
            raise HTTPException(401, "Not signed in")
    except HTTPException as e:
        db.close()
        await ws.close(code=4000 + min(e.status_code, 999) % 1000, reason=str(e.detail)[:100])
        return
    db.close()

    await ws.accept()
    member = Member(ws, role, name)
    await hub.join(interview_id, member)
    if role == "interviewer":
        await hub.send(member, {"type": "code", "code": iv.code, "language": iv.language})
    last = 0.0
    try:
        while True:
            raw = await ws.receive_text()
            if len(raw) > MAX_MESSAGE:
                continue
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if msg.get("type") == "code" and role == "candidate":
                if time.monotonic() - last < MIN_INTERVAL:
                    continue
                last = time.monotonic()
                code, language = str(msg.get("code", "")), str(msg.get("language", ""))
                ok, ends_at = await asyncio.to_thread(_save_code, interview_id, code, language)
                if ends_at:                                  # the candidate's first keystroke started the clock
                    await hub.broadcast(interview_id, {"type": "status", "status": "live", "ends_at": ends_at})
                if ok:
                    await hub.broadcast(interview_id, {"type": "code", "code": code, "language": language,
                                                       "at": views.now().isoformat()}, roles=("interviewer",))
            elif msg.get("type") == "cursor" and role == "candidate":
                await hub.broadcast(interview_id, {"type": "cursor", "line": msg.get("line"), "column": msg.get("column")},
                                    roles=("interviewer",))
            elif msg.get("type") == "ping":
                await hub.send(member, {"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        await hub.leave(interview_id, member)


def _save_code(interview_id: str, code: str, language: str):
    db = SessionLocal()
    try:
        iv = db.get(Interview, interview_id)
        started = iv.status == "scheduled" and svc.start(db, iv, "candidate")
        ok = svc.save_code(db, iv, code, language)
        db.commit()
        return ok, views.ends_at(iv) if started else None
    finally:
        db.close()
