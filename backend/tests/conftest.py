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
    """Create an isolated anonymous session (or test user row with custom email) and return token headers."""
    from datetime import timedelta
    from app.agents.candidate_profile import CandidateProfileAgent
    from app.core.security import create_access_token, hash_password
    from app.models.user import User, UserSettings

    db = TestSessionLocal()
    try:
        user = db.query(User).filter(User.email == email.lower().strip()).first()
        if user is None:
            user = User(
                name=name,
                email=email.lower().strip(),
                password_hash=hash_password(password),
                is_active=True,
            )
            db.add(user)
            db.flush()
            db.add(UserSettings(user_id=user.id))
            db.commit()
            db.refresh(user)
            pa = CandidateProfileAgent()
            pa.get_or_create_profile(db, user)
            pa.get_or_create_preferences(db, user.id)
        token, _jti, _exp = create_access_token(
            subject=user.id,
            expires_delta=timedelta(days=1),
            extra_claims={"anon": True},
        )
        data = {
            "access_token": token,
            "user": {"id": user.id, "name": user.name, "email": user.email},
        }
        return data, f"Bearer {token}"
    finally:
        db.close()
