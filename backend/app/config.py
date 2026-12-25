"""Settings from environment variables (and an optional .env file)."""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
except Exception:
    pass


class Settings:
    def __init__(self) -> None:
        self.database_url = os.getenv("DATABASE_URL", "postgresql+psycopg://postgres@localhost:5432/interview_dev")
        if self.database_url.startswith("postgres://"):           # Render gives postgres://
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgres://"):]
        elif self.database_url.startswith("postgresql://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgresql://"):]
        self.jwt_secret = os.getenv("JWT_SECRET", "dev-secret-change-me-0123456789abcdef0123456789")
        self.jwt_expire_minutes = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
        self.public_url = os.getenv("PUBLIC_URL", "http://localhost:8000").rstrip("/")
        self.demo_mode = os.getenv("DEMO_MODE", "true").lower() == "true"
        # sandbox: "process" (OS limits in the worker) or "docker" (a fresh container per run)
        self.sandbox = os.getenv("SANDBOX", "process")
        self.sandbox_image = os.getenv("SANDBOX_IMAGE", "interview-sandbox:latest")
        self.sandbox_cpus = float(os.getenv("SANDBOX_CPUS", "1"))
        self.workers = int(os.getenv("WORKERS", "2"))               # parallel worker processes
        self.embedded_worker = os.getenv("EMBEDDED_WORKER", "true").lower() == "true"
        self.max_queued_per_interview = int(os.getenv("MAX_QUEUED_PER_INTERVIEW", "3"))
        self.openai_api_key = os.getenv("OPENAI_API_KEY", "")
        self.openai_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.openai_base_url = os.getenv("OPENAI_BASE_URL") or None
        self.invite_days = int(os.getenv("INVITE_DAYS", "7"))

    @property
    def llm_mode(self) -> str:
        return "openai" if self.openai_api_key else "offline"


settings = Settings()
