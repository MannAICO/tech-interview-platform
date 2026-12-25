"""FastAPI application: REST API, WebSocket rooms, the built React frontend, and (optionally) embedded workers."""

from __future__ import annotations

import asyncio
import multiprocessing as mp
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import __version__
from .api.routers import candidate, live, staff
from .config import settings
from .db.session import engine
from .rooms.hub import hub
from .sandbox import backends
from .sandbox.runner import protect_current_process

STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    protect_current_process()
    listener = asyncio.create_task(hub.listen_for_results())
    workers = []
    if settings.embedded_worker:
        # On a single small server (like a free hosting plan) the workers run beside the API as separate processes.
        # In production they'd be their own service: python -m app.jobs.worker
        from .jobs.worker import run_worker
        ctx = mp.get_context("spawn")
        workers = [ctx.Process(target=run_worker, args=(i,), daemon=True) for i in range(max(1, settings.workers))]
        for w in workers:
            w.start()
    yield
    listener.cancel()
    for w in workers:
        w.terminate()


app = FastAPI(title="AI Technical Interview Platform", version=__version__, lifespan=lifespan,
              description="Live coding interviews with a secure code sandbox, a job queue, real-time rooms and an AI "
                          "copilot for the interviewer. The AI never makes hiring decisions.")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])
app.include_router(staff.router)
app.include_router(candidate.router)
app.include_router(live.router)


@app.get("/health")
def health() -> dict:
    with engine.connect() as c:
        c.execute(text("SELECT 1"))
    return {"status": "ok", "version": __version__, "sandbox": backends.status(), "llm_mode": settings.llm_mode,
            "demo_mode": settings.demo_mode}


if (STATIC / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        f = STATIC / path
        return FileResponse(f if path and f.is_file() else STATIC / "index.html")
