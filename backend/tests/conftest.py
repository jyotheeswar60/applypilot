"""Pytest fixtures using an isolated SQLite database and temporary storage directory."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

# Configure test environment BEFORE importing app modules
_TMP_DIR = tempfile.mkdtemp(prefix="ai_job_agent_test_")
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TMP_DIR, 'test.db')}"
os.environ["LOCAL_STORAGE_DIR"] = os.path.join(_TMP_DIR, "storage")
os.environ["OPENAI_API_KEY"] = ""
os.environ["SECRET_KEY"] = "test-secret-key-with-at-least-32-characters-12345"

from app.core.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402

test_engine = create_engine(os.environ["DATABASE_URL"], connect_args={"check_same_thread": False})
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def _override_get_db() -> Generator[Session, None, None]:
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = _override_get_db


@pytest.fixture(autouse=True)
def reset_database() -> Generator[None, None, None]:
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    yield


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def register_and_auth(client: TestClient, *, name: str = "Aarav Sharma", email: str = "aarav@example.com", password: str = "StrongPass123!") -> tuple[dict, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": password, "phone": "+91 9876543210"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    return data, headers["Authorization"]
