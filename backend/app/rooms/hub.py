"""Live interview rooms over WebSockets.

Everyone in an interview joins its room: the candidate and any interviewers. The candidate's editor streams code to
the interviewers; run results, messages and status changes are pushed to everyone, with hidden-test details and
private notes filtered out for the candidate.

Job results come from the worker processes through PostgreSQL LISTEN/NOTIFY, so the worker never needs to know
about WebSockets.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from dataclasses import dataclass, field

import psycopg
from fastapi import WebSocket

from ..config import settings
from ..db.models import Submission
from ..db.session import SessionLocal
from ..jobs import queue
from ..services import views

log = logging.getLogger("rooms")


@dataclass(eq=False)
class Member:
    ws: WebSocket
    role: str                 # candidate | interviewer
    name: str


@dataclass
class Room:
    members: set[Member] = field(default_factory=set)

    def presence(self) -> dict:
        return {"type": "presence", "candidate": any(m.role == "candidate" for m in self.members),
                "interviewers": sorted({m.name for m in self.members if m.role == "interviewer"})}


class Hub:
    def __init__(self) -> None:
        self.rooms: dict[str, Room] = defaultdict(Room)

    async def join(self, interview_id: str, member: Member) -> None:
        self.rooms[interview_id].members.add(member)
        await self.broadcast(interview_id, self.rooms[interview_id].presence())

    async def leave(self, interview_id: str, member: Member) -> None:
        room = self.rooms.get(interview_id)
        if not room:
            return
        room.members.discard(member)
        if room.members:
            await self.broadcast(interview_id, room.presence())
        else:
            self.rooms.pop(interview_id, None)

    async def send(self, member: Member, msg: dict) -> None:
        try:
            await member.ws.send_text(json.dumps(msg, default=str))
        except Exception:
            pass                                     # a closed socket is cleaned up by its own handler

    async def broadcast(self, interview_id: str, msg: dict, roles: tuple[str, ...] = ("candidate", "interviewer"),
                        candidate_msg: dict | None = None) -> None:
        """Send to the room. candidate_msg, if given, replaces msg for the candidate (a filtered version)."""
        room = self.rooms.get(interview_id)
        if not room:
            return
        sends = []
        for m in list(room.members):
            if m.role not in roles:
                continue
            sends.append(self.send(m, candidate_msg if (m.role == "candidate" and candidate_msg) else msg))
        await asyncio.gather(*sends)

    def online(self, interview_id: str) -> dict:
        room = self.rooms.get(interview_id)
        return room.presence() if room else {"type": "presence", "candidate": False, "interviewers": []}

    # --- results from the workers -------------------------------------------------------------------------
    async def listen_for_results(self) -> None:
        """Forever: wait for job_done notifications and push each result into its room."""
        url = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
                    await conn.execute(f"LISTEN {queue.JOB_DONE}")
                    async for note in conn.notifies():
                        data = json.loads(note.payload)
                        if data.get("interview_id") and data["interview_id"] in self.rooms:
                            await self.push_submission(data["interview_id"], data["id"])
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("result listener lost its connection; reconnecting")
                await asyncio.sleep(2)

    async def push_submission(self, interview_id: str, submission_id: int) -> None:
        db = SessionLocal()
        try:
            sub = db.get(Submission, submission_id)
            if not sub:
                return
            full = {"type": "submission", "submission": views.submission(sub, for_candidate=False)}
            limited = {"type": "submission", "submission": views.submission(sub, for_candidate=True)}
        finally:
            db.close()
        await self.broadcast(interview_id, full, candidate_msg=limited)


hub = Hub()
