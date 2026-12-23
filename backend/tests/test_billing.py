"""Tests for Razorpay billing plans, HMAC signature verification, and production safety."""

from __future__ import annotations

import hashlib
import hmac

from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import register_and_auth


def test_billing_plans_and_signature_verification(client: TestClient, monkeypatch) -> None:
    plans = client.get("/api/v1/billing/plans")
    assert plans.status_code == 200
    ids = {p["id"] for p in plans.json()["plans"]}
    assert ids == {"starter", "pro", "teams"}

    _, auth = register_and_auth(client, name="Pay User", email="pay@example.com")

    # Configure fake test Razorpay keys in memory only
    settings = get_settings()
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_123456")
    monkeypatch.setattr(settings, "razorpay_key_secret", "rzp_secret_for_tests")

    # Tampered signature MUST be rejected
    bad = client.post(
        "/api/v1/billing/verify-payment",
        headers={"Authorization": auth},
        json={
            "razorpay_order_id": "order_123",
            "razorpay_payment_id": "pay_456",
            "razorpay_signature": "deadbeef" * 8,
        },
    )
    assert bad.status_code == 400

    # Valid HMAC-SHA256 signature activates Pro plan
    msg = b"order_123|pay_456"
    valid_sig = hmac.new(b"rzp_secret_for_tests", msg, hashlib.sha256).hexdigest()
    ok = client.post(
        "/api/v1/billing/verify-payment",
        headers={"Authorization": auth},
        json={
            "razorpay_order_id": "order_123",
            "razorpay_payment_id": "pay_456",
            "razorpay_signature": valid_sig,
        },
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["verified"] is True
    assert ok.json()["subscription"]["plan"] == "pro"
    assert ok.json()["subscription"]["provider"] == "razorpay"


def test_sandbox_upgrade_blocked_in_production(client: TestClient, monkeypatch) -> None:
    _, auth = register_and_auth(client, name="Prod User", email="produser@example.com")
    settings = get_settings()
    monkeypatch.setattr(settings, "app_env", "production")
    resp = client.post("/api/v1/billing/dev-sandbox-upgrade", headers={"Authorization": auth})
    assert resp.status_code == 403
