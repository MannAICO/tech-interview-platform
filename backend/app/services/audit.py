"""A simple audit trail: who did what, when (interviewers, candidates and the AI copilot)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..db.models import AuditLog


def record(db: Session, actor: str, action: str, entity_id: str = "", details: dict | None = None) -> None:
    db.add(AuditLog(actor=actor, action=action, entity_id=entity_id, details=details or {}))
