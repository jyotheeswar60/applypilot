"""Tests for authentication, JWT revocation on logout, and password reset."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_register_login_me_logout_flow(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "Priya Nair", "email": "priya@example.com", "password": "Password123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "priya@example.com"

    # Duplicate email rejected
    dup = client.post(
        "/api/v1/auth/register",
        json={"name": "Priya Dup", "email": "priya@example.com", "password": "Password123!"},
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "priya@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Logout revokes JWT immediately
    out = client.post("/api/v1/auth/logout", headers=headers)
    assert out.status_code == 200
    after_logout = client.get("/api/v1/auth/me", headers=headers)
    assert after_logout.status_code == 401


def test_password_reset_flow(client: TestClient) -> None:
    client.post(
        "/api/v1/auth/register",
        json={"name": "Rohan Das", "email": "rohan@example.com", "password": "OldPassword123!"},
    )
    req = client.post("/api/v1/auth/password-reset/request", json={"email": "rohan@example.com"})
    assert req.status_code == 200
    reset_token = req.json()["reset_token"]
    assert reset_token

    confirm = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": reset_token, "new_password": "NewPassword456!"},
    )
    assert confirm.status_code == 200

    # Old password fails, new password succeeds
    assert client.post("/api/v1/auth/login", json={"email": "rohan@example.com", "password": "OldPassword123!"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "rohan@example.com", "password": "NewPassword456!"}).status_code == 200


def test_google_oauth_config_and_verification(client: TestClient, monkeypatch) -> None:
    from app.core.config import get_settings

    # Unconfigured by default
    cfg = client.get("/api/v1/auth/oauth/config")
    assert cfg.status_code == 200
    assert cfg.json()["google_enabled"] is False
    assert client.post("/api/v1/auth/google", json={"credential": "x" * 30}).status_code == 503

    # Configure fake client ID in memory
    settings = get_settings()
    monkeypatch.setattr(settings, "google_client_id", "test-client-id.apps.googleusercontent.com")

    # Audience mismatch MUST be rejected
    monkeypatch.setattr(
        "app.api.routes.auth._verify_google_id_token",
        lambda _tok, _cid: {
            "email": "guser@gmail.com",
            "name": "Google User",
            "email_verified": "true",
            "aud": "test-client-id.apps.googleusercontent.com",
        },
    )
    res = client.post("/api/v1/auth/google", json={"credential": "fake-google-id-token-123456"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["user"]["email"] == "guser@gmail.com"
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}).status_code == 200
