"""Tests run against a real PostgreSQL database, bootstrapped once per session (TEST_DATABASE_URL to override)."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL",
                                            "postgresql+psycopg://postgres@localhost:5432/interview_test")
os.environ["OPENAI_API_KEY"] = ""
os.environ["EMBEDDED_WORKER"] = "false"          # tests run jobs themselves with process_one()
os.environ.setdefault("JWT_SECRET", "test-secret-that-is-long-enough-for-hs256-0123")


@pytest.fixture(scope="session", autouse=True)
def database():
    from scripts.bootstrap import main as bootstrap
    bootstrap()
    yield


@pytest.fixture(scope="session")
def client(database):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


def login(client, email="interviewer@demo.dev"):
    r = client.post("/api/auth/login", json={"email": email, "password": "demo1234"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()["token"]


@pytest.fixture(scope="session")
def staff(client):
    return login(client)[0]


def drain():
    """Run every queued job now (what the worker processes do in production)."""
    from app.jobs.worker import process_one
    n = 0
    while process_one("test"):
        n += 1
    return n


def new_interview(client, staff, problem_id="two-sum", language="python"):
    r = client.post("/api/interviews", headers=staff, json={"candidate_name": "Test Candidate",
                                                             "problem_id": problem_id, "language": language})
    assert r.status_code == 200, r.text
    return r.json()["id"], r.json()["invite_link"].rsplit("/", 1)[1]
