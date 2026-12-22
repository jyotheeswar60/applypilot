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
