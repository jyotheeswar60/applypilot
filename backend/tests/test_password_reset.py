"""Comprehensive tests for password reset: HTML email, URL safety, validation, revocation & edge cases."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.models.user import PasswordResetToken, User
from app.services.email_service import SMTPConfig


def test_full_password_reset_flow_and_session_revocation(client: TestClient, db_session, monkeypatch) -> None:
    sent_emails: list[dict] = []

    def fake_smtp_config(db=None, user_id=None):
        return SMTPConfig(
            host="smtp.gmail.com",
            port=587,
            user="noreply@applypilot.online",
            password="app-password",
            from_email="noreply@applypilot.online",
            use_tls=True,
            source="env",
        )

    def fake_send(**kwargs):
        sent_emails.append(kwargs)
        return True, None

    settings = get_settings()
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "frontend_url", "https://applypilot.online")
    monkeypatch.setattr("app.api.routes.auth.resolve_smtp_config", fake_smtp_config)
    monkeypatch.setattr("app.api.routes.auth.send_email_detailed", fake_send)

    # 1. Register user and capture original login token
    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "Reset Tester", "email": "resetme@example.com", "password": "OldPassword123!"},
    )
    assert reg.status_code == 201
    old_auth = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=old_auth).status_code == 200

    # 2. Request reset for registered email
    req = client.post("/api/v1/auth/password-reset/request", json={"email": "resetme@example.com"})
    assert req.status_code == 200
    assert req.json()["reset_token"] is None  # Never leak raw token in production response
    assert len(sent_emails) == 1

    mail = sent_emails[0]
    assert mail["to_email"] == "resetme@example.com"
    assert mail["subject"] == "Reset Your ApplyPilot Password"
    assert "Reset Password" in mail["html_body"]
    assert "localhost" not in mail["body"]
    assert "localhost" not in mail["html_body"]
    assert "https://applypilot.online/web/index.html?reset_token=" in mail["body"]

    # Extract raw token from email body URL
    url_line = next(line for line in mail["body"].splitlines() if line.startswith("https://applypilot.online"))
    raw_token = parse_qs(urlparse(url_line).query)["reset_token"][0]

    # DB must store ONLY a SHA-256 hash, never the raw token
    user = db_session.query(User).filter(User.email == "resetme@example.com").first()
    tok_row = db_session.query(PasswordResetToken).filter(PasswordResetToken.user_id == user.id).first()
    assert tok_row.token_hash != raw_token
    assert len(tok_row.token_hash) == 64

    # 3. Validate token endpoint confirms valid
    val = client.get("/api/v1/auth/password-reset/validate", params={"token": raw_token})
    assert val.status_code == 200
    assert val.json()["valid"] is True

    # 4. Weak password rejected
    weak = client.post("/api/v1/auth/password-reset/confirm", json={"token": raw_token, "new_password": "short"})
    assert weak.status_code == 422

    # 5. Confirm password reset with strong new password
    conf = client.post("/api/v1/auth/password-reset/confirm", json={"token": raw_token, "new_password": "NewStrongPassword456!"})
    assert conf.status_code == 200

    # 6. Old password fails, new password succeeds
    assert client.post("/api/v1/auth/login", json={"email": "resetme@example.com", "password": "OldPassword123!"}).status_code == 401
    new_login = client.post("/api/v1/auth/login", json={"email": "resetme@example.com", "password": "NewStrongPassword456!"})
    assert new_login.status_code == 200

    # 7. Old session JWT was revoked on password reset
    assert client.get("/api/v1/auth/me", headers=old_auth).status_code == 401

    # 8. Reusing the same reset token must fail
    assert client.get("/api/v1/auth/password-reset/validate", params={"token": raw_token}).status_code == 400
    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": raw_token, "new_password": "AnotherPassword789!"}).status_code == 400


def test_password_reset_edge_cases(client: TestClient, db_session, monkeypatch) -> None:
    sent_emails: list[dict] = []
    monkeypatch.setattr("app.api.routes.auth.resolve_smtp_config", lambda db=None, user_id=None: None)

    # Invalid email format -> 422
    assert client.post("/api/v1/auth/password-reset/request", json={"email": "not-an-email"}).status_code == 422

    # Unknown email -> generic 200, no email sent, no token leaked
    unk = client.post("/api/v1/auth/password-reset/request", json={"email": "nobody.here@example.com"})
    assert unk.status_code == 200
    assert unk.json()["reset_token"] is None
    assert len(sent_emails) == 0

    # Invalid token -> 400
    assert client.get("/api/v1/auth/password-reset/validate", params={"token": "x" * 32}).status_code == 400
    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": "x" * 32, "new_password": "ValidPassword123!"}).status_code == 400

    # Multiple requests invalidate earlier unused token
    client.post("/api/v1/auth/register", json={"name": "Multi Reset", "email": "multi@example.com", "password": "FirstPassword123!"})
    r1 = client.post("/api/v1/auth/password-reset/request", json={"email": "multi@example.com"}).json()["reset_token"]
    r2 = client.post("/api/v1/auth/password-reset/request", json={"email": "multi@example.com"}).json()["reset_token"]
    assert r1 and r2 and r1 != r2
    assert client.get("/api/v1/auth/password-reset/validate", params={"token": r1}).status_code == 400
    assert client.get("/api/v1/auth/password-reset/validate", params={"token": r2}).status_code == 200

    # Expired token -> 400
    user = db_session.query(User).filter(User.email == "multi@example.com").first()
    tok_rows = db_session.query(PasswordResetToken).filter(PasswordResetToken.user_id == user.id, PasswordResetToken.used.is_(False)).all()
    for row in tok_rows:
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()
    assert client.get("/api/v1/auth/password-reset/validate", params={"token": r2}).status_code == 400
    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": r2, "new_password": "ValidPassword123!"}).status_code == 400
