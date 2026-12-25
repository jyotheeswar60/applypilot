"""Tests for Phase 2–10 ApplyPilot upgrades (security, logout-all, export, admin, reminders, tones)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import register_and_auth


def test_security_headers_and_no_localhost_docs_links(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("permissions-policy") == "camera=(), microphone=(), geolocation=()"

    html = client.get("/").text
    assert "http://localhost:8000/docs" not in html
    assert "https://api.applypilot.online/docs" in html
    assert 'data-legal="privacy"' in html
    assert 'data-legal="terms"' in html


def test_logout_all_devices_revokes_existing_sessions(client: TestClient) -> None:
    _user, auth_token = register_and_auth(client, name="Session User", email="sess@example.com")
    assert client.get("/api/v1/auth/me", headers={"Authorization": auth_token}).status_code == 200

    # Simulate a second login token
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "sess@example.com", "password": "StrongPass123!"},
    )
    assert login_resp.status_code == 200
    second_auth = f"Bearer {login_resp.json()['access_token']}"

    out = client.post("/api/v1/auth/logout-all", headers={"Authorization": auth_token})
    assert out.status_code == 200

    # Both tokens must now be rejected
    assert client.get("/api/v1/auth/me", headers={"Authorization": auth_token}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": second_auth}).status_code == 401


def test_data_export_excludes_secrets_and_is_user_scoped(client: TestClient) -> None:
    _, auth = register_and_auth(client, name="Export User", email="export@example.com")
    client.put(
        "/api/v1/settings/connectors/greenhouse",
        headers={"Authorization": auth},
        json={"is_enabled": True, "boards": ["razorpay"], "api_key": "super-secret-gh-token"},
    )

    exp = client.get("/api/v1/settings/export", headers={"Authorization": auth})
    assert exp.status_code == 200, exp.text
    raw = exp.text
    assert "super-secret-gh-token" not in raw
    assert "password_hash" not in raw
    body = exp.json()
    assert body["account"]["email"] == "export@example.com"


def test_admin_overview_strictly_gated_by_allowlist(client: TestClient, monkeypatch) -> None:
    _, user_auth = register_and_auth(client, name="Normal User", email="normal@example.com")
    _, admin_auth = register_and_auth(client, name="Admin User", email="boss@applypilot.online")
    monkeypatch.setattr(get_settings(), "admin_emails", "boss@applypilot.online")

    assert client.get("/api/v1/settings/me/roles", headers={"Authorization": user_auth}).json()["is_admin"] is False
    assert client.get("/api/v1/settings/admin/overview", headers={"Authorization": user_auth}).status_code == 403

    assert client.get("/api/v1/settings/me/roles", headers={"Authorization": admin_auth}).json()["is_admin"] is True
    ov = client.get("/api/v1/settings/admin/overview", headers={"Authorization": admin_auth})
    assert ov.status_code == 200
    data = ov.json()
    assert data["total_users"] >= 2
    assert data["database_status"] == "connected"
    assert "normal@example.com" not in ov.text  # zero candidate PII exposed


def test_reminders_create_and_delete(client: TestClient) -> None:
    _, auth = register_and_auth(client, name="Rem User", email="rem@example.com")
    created = client.post(
        "/api/v1/notifications/reminders",
        headers={"Authorization": auth},
        json={"message": "Technical round with FinTech", "due_date": "2026-12-30"},
    )
    assert created.status_code == 201
    rid = created.json()["id"]
    assert created.json()["notification_type"] == "reminder"

    deleted = client.delete(f"/api/v1/notifications/{rid}", headers={"Authorization": auth})
    assert deleted.status_code == 200


def test_cover_letter_tone_regeneration_resets_approval_hash(client: TestClient) -> None:
    _, auth = register_and_auth(client, name="Tone User", email="tone@example.com")
    job = client.post(
        "/api/v1/jobs/import",
        headers={"Authorization": auth},
        json={
            "title": "Python Developer",
            "company": "Zoho Labs",
            "location": "Chennai",
            "description": "Build backend APIs in Python and SQL.",
            "source": "company_career",
            "job_url": "https://example.com/zoho-python",
        },
    ).json()["job"]

    prep = client.post(
        "/api/v1/applications/prepare",
        headers={"Authorization": auth},
        json={"job_id": job["id"]},
    )
    assert prep.status_code == 201
    app_id = prep.json()["id"]
    hash_v1 = prep.json()["current_content_hash"]

    regen_concise = client.post(
        f"/api/v1/applications/{app_id}/cover-letter/regenerate",
        headers={"Authorization": auth},
        json={"tone": "concise"},
    )
    assert regen_concise.status_code == 200, regen_concise.text
    assert regen_concise.json()["current_content_hash"] != hash_v1
    assert "Best regards," in regen_concise.json()["cover_letter_text"]

    regen_enth = client.post(
        f"/api/v1/applications/{app_id}/cover-letter/regenerate",
        headers={"Authorization": auth},
        json={"tone": "enthusiastic"},
    )
    assert regen_enth.status_code == 200
    assert "excited" in regen_enth.json()["cover_letter_text"].lower()
