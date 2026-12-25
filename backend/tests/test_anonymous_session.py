"""Tests for anonymous zero-login sessions, isolation, retention cleanup, Skill Gaps & Interview Prep."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.models.user import User


def test_landing_page_has_no_auth_wall_or_login_ui(client: TestClient) -> None:
    html = client.get("/").text
    assert 'id="view-auth"' not in html
    assert "data-auth-mode" not in html
    assert "Start for Free" in html
    assert "Your next job starts with a" in html
    assert "Example Preview" in html
    assert "http://localhost:8000/docs" not in html
    # Public API docs must not expose removed /auth/login or /auth/register routes
    schema = client.get("/openapi.json").json()
    assert "/api/v1/auth/login" not in schema["paths"]
    assert "/api/v1/auth/register" not in schema["paths"]
    assert "/api/v1/session/init" in schema["paths"]


def test_anonymous_session_init_refresh_and_isolation() -> None:
    from app.main import app

    # Two independent browser clients simulating two different visitors
    client_a = TestClient(app)
    client_b = TestClient(app)

    # Visitor A starts without any signup or password
    init_a = client_a.post("/api/v1/session/init")
    assert init_a.status_code == 200, init_a.text
    a_data = init_a.json()
    tok_a = a_data["session_token"]
    assert a_data["retention_days"] >= 1
    assert "No sign-up required" in a_data["retention_notice"]

    # Refreshing with existing token (or cookie) returns the SAME session workspace
    re_a = client_a.post("/api/v1/session/init", headers={"X-Session-Token": tok_a})
    assert re_a.status_code == 200
    assert re_a.json()["session_id"] == a_data["session_id"]

    # Visitor A saves profile data
    prof_a = client_a.put(
        "/api/v1/resume/profile",
        headers={"X-Session-Token": tok_a},
        json={"full_name": "Visitor Alpha", "skills": {"technical": ["Python", "SQL"], "soft": []}},
    )
    assert prof_a.status_code == 200

    # Visitor B starts a separate anonymous session
    tok_b = client_b.post("/api/v1/session/init").json()["session_token"]
    assert tok_b != tok_a

    # Visitor B CANNOT see Visitor A's profile or data export
    prof_b = client_b.get("/api/v1/resume/profile", headers={"X-Session-Token": tok_b}).json()
    assert prof_b.get("full_name") != "Visitor Alpha"
    exp_b = client_b.get("/api/v1/settings/export", headers={"X-Session-Token": tok_b}).text
    assert "Visitor Alpha" not in exp_b

    # Visitor A clears all their data; token immediately stops working
    cleared = client_a.delete("/api/v1/session/clear", headers={"X-Session-Token": tok_a})
    assert cleared.status_code == 200
    assert client_a.get("/api/v1/session/me", headers={"X-Session-Token": tok_a}).status_code == 401


def test_anonymous_session_cleanup_requires_cron_secret(client: TestClient, db_session, monkeypatch) -> None:
    assert client.post("/api/v1/session/cleanup").status_code == 403
    monkeypatch.setattr(get_settings(), "cron_secret", "clean-secret-xyz")

    old_tok = client.post("/api/v1/session/init").json()["session_token"]
    old_id = client.get("/api/v1/session/me", headers={"X-Session-Token": old_tok}).json()["session_id"]
    old_user = db_session.query(User).filter(User.id == old_id).first()
    old_user.created_at = datetime.now(timezone.utc) - timedelta(days=45)
    db_session.commit()

    res = client.post("/api/v1/session/cleanup", headers={"X-Cron-Secret": "clean-secret-xyz"})
    assert res.status_code == 200
    assert res.json()["deleted_sessions"] >= 1


def test_skill_roadmap_and_interview_prep_endpoints(client: TestClient) -> None:
    tok = client.post("/api/v1/session/init").json()["session_token"]
    hdr = {"X-Session-Token": tok}

    client.put(
        "/api/v1/resume/profile",
        headers=hdr,
        json={
            "full_name": "Priya Nair",
            "skills": {"technical": ["Python", "SQL", "FastAPI"], "soft": ["Communication"]},
            "experience": [{"title": "Intern", "company": "StartupX", "description": "Built REST APIs."}],
            "projects": [{"name": "NotesAPI", "technologies": ["Python"], "description": "CRUD service."}],
        },
    )

    rm = client.post(
        "/api/v1/insights/skill-roadmap",
        headers=hdr,
        json={"target_role": "Python Backend Developer", "job_description": "Need Python, Docker, Kubernetes, PostgreSQL."},
    )
    assert rm.status_code == 200, rm.text
    rm_body = rm.json()
    assert any("python" in s.lower() for s in rm_body["possessed_skills"])
    assert any("docker" in s.lower() for s in rm_body["missing_skills"])
    assert len(rm_body["roadmap"]) >= 1

    prep = client.post(
        "/api/v1/insights/interview-prep",
        headers=hdr,
        json={"job_title": "Python Backend Developer", "company": "Razorpay", "job_description": "FastAPI and Docker"},
    )
    assert prep.status_code == 200
    p_body = prep.json()
    assert len(p_body["technical_questions"]) >= 1
    assert len(p_body["resume_questions"]) >= 1
    assert len(p_body["hr_questions"]) == 3

    fb = client.post(
        "/api/v1/insights/interview-feedback",
        headers=hdr,
        json={
            "question": "Describe a project using Python.",
            "answer": "During my internship project I built a Python FastAPI service when our team faced slow manual reporting, and it reduced processing time by 40%.",
            "target_skills": ["Python", "FastAPI"],
        },
    )
    assert fb.status_code == 200
    assert fb.json()["score"] >= 70
    assert "Python" in fb.json()["matched_skills"]
