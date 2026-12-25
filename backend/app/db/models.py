"""Database schema (SQLAlchemy 2.0)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    """Interviewers and admins. Candidates have no account: they join with a one-time invite link."""
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    role: Mapped[str] = mapped_column(String(12))                       # interviewer | admin
    password_hash: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Problem(Base):
    __tablename__ = "problems"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)      # slug
    title: Mapped[str] = mapped_column(String(120))
    difficulty: Mapped[str] = mapped_column(String(10))                 # easy | medium | hard
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(40)))
    statement_md: Mapped[str] = mapped_column(Text)
    starter_code: Mapped[dict[str, str]] = mapped_column(JSONB)         # language -> code
    time_limit_ms: Mapped[int] = mapped_column(Integer, default=2000)
    memory_mb: Mapped[int] = mapped_column(Integer, default=128)
    follow_ups: Mapped[list[str]] = mapped_column(JSONB, default=list)  # questions an interviewer can ask next
    expected_complexity: Mapped[str] = mapped_column(String(120), default="")
    # interviewer-written problems: who wrote it, and whether it may be used yet. A problem saved with a reference
    # solution stays a draft until that solution passes every test.
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    ready: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    check_submission_id: Mapped[Optional[int]] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class TestCaseRow(Base):
    __tablename__ = "test_cases"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    problem_id: Mapped[str] = mapped_column(ForeignKey("problems.id"), index=True)
    idx: Mapped[int] = mapped_column(Integer)
    input: Mapped[str] = mapped_column(Text)
    expected: Mapped[str] = mapped_column(Text)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    label: Mapped[str] = mapped_column(String(80), default="")


class Interview(Base):
    __tablename__ = "interviews"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    candidate_name: Mapped[str] = mapped_column(String(120))
    candidate_email: Mapped[str] = mapped_column(String(200), default="")
    interviewer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    problem_id: Mapped[str] = mapped_column(ForeignKey("problems.id"))  # current problem (can change mid-interview)
    language: Mapped[str] = mapped_column(String(20), default="python")
    status: Mapped[str] = mapped_column(String(12), default="scheduled")  # scheduled | live | completed | cancelled
    duration_min: Mapped[int] = mapped_column(Integer, default=45)
    invite_hash: Mapped[str] = mapped_column(String(64), unique=True)   # SHA-256 of the candidate's link token
    invite_expires_at: Mapped[datetime] = mapped_column(DateTime)
    job_description: Mapped[str] = mapped_column(Text, default="")
    plan: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)       # copilot's assessment plan, if used
    code: Mapped[str] = mapped_column(Text, default="")                 # latest code in the editor
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class CodeSnapshot(Base):
    """The editor's contents over time, for replaying how the candidate worked."""
    __tablename__ = "code_snapshots"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    interview_id: Mapped[str] = mapped_column(ForeignKey("interviews.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    problem_id: Mapped[str] = mapped_column(String(60))
    language: Mapped[str] = mapped_column(String(20))
    code: Mapped[str] = mapped_column(Text)


class Submission(Base):
    """A run (public tests or custom input) or a submit (all tests, including hidden). Also the job queue:
    workers claim queued rows with SELECT ... FOR UPDATE SKIP LOCKED."""
    __tablename__ = "submissions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    interview_id: Mapped[Optional[str]] = mapped_column(ForeignKey("interviews.id"), index=True)
    problem_id: Mapped[str] = mapped_column(ForeignKey("problems.id"))
    language: Mapped[str] = mapped_column(String(20))
    code: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(10))                       # run | submit | custom | check | bench
    custom_input: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="queued")   # queued | running | done | failed
    verdict: Mapped[Optional[str]] = mapped_column(String(20))
    passed: Mapped[Optional[int]] = mapped_column(Integer)
    total: Mapped[Optional[int]] = mapped_column(Integer)
    max_time_ms: Mapped[Optional[int]] = mapped_column(Integer)
    max_memory_kb: Mapped[Optional[int]] = mapped_column(Integer)
    results: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSONB)
    message: Mapped[str] = mapped_column(Text, default="")
    backend: Mapped[Optional[str]] = mapped_column(String(10))
    worker: Mapped[Optional[str]] = mapped_column(String(40))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    queued_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    __table_args__ = (Index("ix_submissions_queue", "status", "id"),)


class Note(Base):
    """Private interviewer notes (never shown to the candidate) and chat messages to the candidate."""
    __tablename__ = "notes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    interview_id: Mapped[str] = mapped_column(ForeignKey("interviews.id"), index=True)
    author: Mapped[str] = mapped_column(String(20))                     # user id, or "candidate"
    kind: Mapped[str] = mapped_column(String(10))                       # note | message
    text: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Evaluation(Base):
    """The interviewer's rubric scores and decision. The AI's evidence summary is kept beside it, clearly separate."""
    __tablename__ = "evaluations"
    interview_id: Mapped[str] = mapped_column(ForeignKey("interviews.id"), primary_key=True)
    scores: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)         # rubric area -> 1..4 + comment
    decision: Mapped[Optional[str]] = mapped_column(String(20))                 # strong_yes | yes | no | strong_no
    comment: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB)           # AI evidence summary (no verdict)
    decided_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class Feedback(Base):
    """The page the candidate sees after the interview. Private until the interviewer shares it."""
    __tablename__ = "feedback"
    interview_id: Mapped[str] = mapped_column(ForeignKey("interviews.id"), primary_key=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)        # message, went_well, improve, learn
    shared_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    shared_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    actor: Mapped[str] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str] = mapped_column(String(60), default="")
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
