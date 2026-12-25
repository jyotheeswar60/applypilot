"""Tests for Guest + Registered Freemium system: access control, daily limits, and guest data migration."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_landing_and_openapi_expose_guest_and_optional_auth(client: TestClient) -> None:
    html = client.get("/").text
    assert "Try for Free" in html
    assert "Sign Up / Login" in html
    assert 'id="access-tiers"' in html
    assert "Guest Workspace" in html
    assert "Registered Free User" in html

    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/session/init" in paths
    assert "/api/v1/session/usage" in paths
    assert "/api/v1/session/sample-cover-letter" in paths
    assert "/api/v1/auth/register" in paths
    assert "/api/v1/auth/login" in paths


def test_guest_daily_limits_and_registered_only_gates() -> None:
    guest_client = TestClient(app)
    init = guest_client.post("/api/v1/session/init").json()
    hdr = {"X-Session-Token": init["session_token"]}

    usage = guest_client.get("/api/v1/session/usage", headers=hdr).json()
    assert usage["tier"] == "guest"
    assert usage["is_guest"] is True
    assert usage["limits"]["resume_analyses_per_day"] == 3
    assert usage["limits"]["cover_letters_per_day"] == 2
    assert usage["features"]["skill_gap_roadmap"] is False
    assert usage["features"]["interview_prep"] is False

    # Registered-only endpoints must reject guest sessions with 403
    assert guest_client.post("/api/v1/insights/skill-roadmap", headers=hdr, json={"target_role": "Python"}).status_code == 403
    assert guest_client.post("/api/v1/insights/interview-prep", headers=hdr, json={"job_title": "Python"}).status_code == 403
    assert guest_client.post("/api/v1/insights/interview-feedback", headers=hdr, json={"question": "Why us?", "answer": "Great team"}).status_code == 403
    assert guest_client.post("/api/v1/applications/prepare", headers=hdr, json={"job_id": "missing"}).status_code == 403
    assert guest_client.post("/api/v1/applications/autopilot", headers=hdr, json={"query": "Python"}).status_code == 403

    # Guest ATS analysis limit: 3 allowed, 4th blocked with 429
    for _ in range(3):
        r = guest_client.post("/api/v1/resume/analyze", headers=hdr, json={"template": "classic_ats", "resume_data": {"full_name": "Guest"}})
        assert r.status_code == 200
    r4 = guest_client.post("/api/v1/resume/analyze", headers=hdr, json={"template": "classic_ats", "resume_data": {"full_name": "Guest"}})
    assert r4.status_code == 429
    assert "Daily limit reached" in r4.json()["detail"]

    # Guest sample cover letter limit: 2 allowed, 3rd blocked with 429
    for _ in range(2):
        cl = guest_client.post("/api/v1/session/sample-cover-letter", headers=hdr, json={"job_title": "Developer", "company": "Acme"})
        assert cl.status_code == 200
    cl3 = guest_client.post("/api/v1/session/sample-cover-letter", headers=hdr, json={"job_title": "Developer", "company": "Acme"})
    assert cl3.status_code == 429


def test_guest_to_registered_data_migration_and_hijack_prevention() -> None:
    guest_client = TestClient(app)
    guest_tok = guest_client.post("/api/v1/session/init").json()["session_token"]
    guest_hdr = {"X-Session-Token": guest_tok}

    guest_client.put(
        "/api/v1/resume/profile",
        headers=guest_hdr,
        json={"full_name": "Meera Krishnan", "skills": {"technical": ["Python", "SQL"], "soft": []}},
    )

    # Register WITH consent to migrate guest data
    reg = guest_client.post(
        "/api/v1/auth/register",
        headers=guest_hdr,
        json={
            "name": "Meera Krishnan",
            "email": "meera.migrate@example.com",
            "password": "StrongPass123!",
            "migrate_guest_data": True,
        },
    )
    assert reg.status_code == 201, reg.text
    reg_body = reg.json()
    assert reg_body["user"]["is_guest"] is False
    assert reg_body["user"]["tier"] == "registered"
    reg_hdr = {"Authorization": f"Bearer {reg_body['access_token']}"}

    # Migrated profile & skills must be present on the new registered account
    prof = guest_client.get("/api/v1/resume/profile", headers=reg_hdr).json()
    assert prof["full_name"] == "Meera Krishnan"
    assert "Python" in prof["skills"]["technical"]

    # Registered user now unlocks Skill Gap Roadmap & Interview Prep
    rm = guest_client.post("/api/v1/insights/skill-roadmap", headers=reg_hdr, json={"target_role": "Python Backend Developer"})
    assert rm.status_code == 200
    assert any("python" in s.lower() for s in rm.json()["possessed_skills"])

    # Security: another user registering with migrate_guest_data=true using Meera's REGISTERED token must NOT steal her data
    attacker_client = TestClient(app)
    atk = attacker_client.post(
        "/api/v1/auth/register",
        headers=reg_hdr,
        json={
            "name": "Attacker",
            "email": "attacker.nomigrate@example.com",
            "password": "StrongPass123!",
            "migrate_guest_data": True,
        },
    )
    assert atk.status_code == 201
    atk_hdr = {"Authorization": f"Bearer {atk.json()['access_token']}"}
    atk_prof = attacker_client.get("/api/v1/resume/profile", headers=atk_hdr).json()
    assert atk_prof.get("full_name") != "Meera Krishnan"
    # Original Meera account must remain intact
    assert guest_client.get("/api/v1/resume/profile", headers=reg_hdr).json()["full_name"] == "Meera Krishnan"
