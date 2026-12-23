"""Billing & Razorpay checkout routes for ApplyPilot plans.

Uses real Razorpay Orders API + constant-time HMAC-SHA256 signature verification
when RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET are configured. Never fakes a real charge.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from datetime import datetime, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import get_logger, safe_error_summary
from app.models.activity import ActivityLog, Notification
from app.models.user import ConnectorConfig, User
from app.services.email_service import send_email_notification

logger = get_logger(__name__)
router = APIRouter(prefix="/billing", tags=["Billing"])

BILLING_PLATFORM_KEY = "billing_subscription"


class CreateOrderRequest(BaseModel):
    plan: str = Field(default="pro", pattern="^(pro)$")


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str = Field(..., min_length=4, max_length=120)
    razorpay_payment_id: str = Field(..., min_length=4, max_length=120)
    razorpay_signature: str = Field(..., min_length=16, max_length=256)


def _razorpay_configured() -> bool:
    s = get_settings()
    return bool(s.razorpay_key_id.strip() and s.razorpay_key_secret.strip())


def _get_subscription_record(db: Session, user_id: str) -> Optional[ConnectorConfig]:
    return (
        db.query(ConnectorConfig)
        .filter(ConnectorConfig.user_id == user_id, ConnectorConfig.platform == BILLING_PLATFORM_KEY)
        .first()
    )


def _save_subscription(
    db: Session,
    *,
    user: User,
    plan: str,
    status_value: str,
    provider: str,
    order_id: Optional[str] = None,
    payment_id: Optional[str] = None,
) -> dict:
    rec = _get_subscription_record(db, user.id)
    if rec is None:
        rec = ConnectorConfig(user_id=user.id, platform=BILLING_PLATFORM_KEY, is_enabled=True, config_json={})
        db.add(rec)
    now_iso = datetime.now(timezone.utc).isoformat()
    rec.config_json = {
        "plan": plan,
        "status": status_value,
        "provider": provider,
        "order_id": order_id,
        "payment_id": payment_id,
        "updated_at": now_iso,
    }
    db.add(
        ActivityLog(
            user_id=user.id,
            action="subscription_updated",
            details={"plan": plan, "status": status_value, "provider": provider},
        )
    )
    db.add(
        Notification(
            user_id=user.id,
            notification_type="billing_updated",
            message=f"Your ApplyPilot plan is now {plan.title()} ({status_value}, via {provider}).",
            metadata_json={"plan": plan, "provider": provider},
        )
    )
    db.commit()
    if provider == "razorpay":
        send_email_notification(
            to_email=user.email,
            subject="ApplyPilot Pro Subscription Activated",
            body=(
                f"Hi {user.name},\n\n"
                f"Thank you! Your payment (ID: {payment_id}) was verified and your "
                "ApplyPilot Pro plan is now active."
            ),
            db=db,
            user_id=user.id,
        )
    return rec.config_json


def verify_razorpay_signature(order_id: str, payment_id: str, signature: str, secret: str) -> bool:
    """Verify Razorpay HMAC-SHA256 payment signature using constant-time comparison."""
    message = f"{order_id}|{payment_id}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


@router.get("/plans")
def list_plans() -> dict:
    s = get_settings()
    return {
        "currency": "INR",
        "razorpay_configured": _razorpay_configured(),
        "dev_sandbox_allowed": s.app_env in {"development", "test"},
        "plans": [
            {
                "id": "starter",
                "name": "Starter",
                "price_inr": 0,
                "interval": "forever",
                "features": [
                    "PDF & DOCX resume parsing",
                    "Live Remotive & Arbeitnow discovery",
                    "Greenhouse & Lever public boards",
                    "Weighted 0–100% compatibility scoring",
                    "Approval queue & lifecycle tracker",
                ],
            },
            {
                "id": "pro",
                "name": "Pro",
                "price_inr": s.pro_plan_price_inr,
                "interval": "month",
                "features": [
                    "Everything in Starter",
                    "OpenAI-enhanced tailoring & cover letters",
                    "Batch prepare & approve workflows",
                    "Skill gap insights & CSV exports",
                    "Personal Gmail / SMTP alerts & recruiter emails",
                ],
            },
            {
                "id": "teams",
                "name": "Teams & Colleges",
                "price_inr": None,
                "interval": "custom",
                "features": [
                    "Dedicated PostgreSQL & Redis deployment",
                    "Authorized ATS partner integrations",
                    "Centralized audit logs & support",
                ],
            },
        ],
    }


@router.get("/subscription")
def get_subscription(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    rec = _get_subscription_record(db, current_user.id)
    s = get_settings()
    base = {
        "plan": "starter",
        "status": "active",
        "provider": "free",
        "order_id": None,
        "payment_id": None,
        "updated_at": None,
        "razorpay_configured": _razorpay_configured(),
        "dev_sandbox_allowed": s.app_env in {"development", "test"},
    }
    if rec and rec.config_json:
        base.update(rec.config_json)
    return base


@router.post("/create-order")
def create_razorpay_order(
    payload: CreateOrderRequest,
    current_user: User = Depends(get_current_user),
) -> dict:
    s = get_settings()
    amount_inr = s.pro_plan_price_inr
    amount_paise = amount_inr * 100

    if not _razorpay_configured():
        return {
            "mode": "not_configured",
            "amount_inr": amount_inr,
            "currency": "INR",
            "message": (
                "Razorpay keys are not configured yet. Add RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET "
                "to .env (from https://dashboard.razorpay.com/app/keys) to accept real payments."
            ),
        }

    auth_str = base64.b64encode(f"{s.razorpay_key_id}:{s.razorpay_key_secret}".encode("utf-8")).decode("utf-8")
    order_payload = {
        "amount": amount_paise,
        "currency": "INR",
        "receipt": f"applypilot_{current_user.id[:8]}_{int(datetime.now(timezone.utc).timestamp())}",
        "notes": {"user_id": current_user.id, "plan": payload.plan},
    }
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                "https://api.razorpay.com/v1/orders",
                headers={"Authorization": f"Basic {auth_str}", "Content-Type": "application/json"},
                json=order_payload,
            )
            resp.raise_for_status()
            order = resp.json()
    except Exception as exc:
        logger.error("Razorpay order creation failed: %s", safe_error_summary(exc))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not create Razorpay order. Verify RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET.",
        )

    return {
        "mode": "razorpay",
        "key_id": s.razorpay_key_id,
        "order_id": order["id"],
        "amount": order["amount"],
        "currency": order["currency"],
        "amount_inr": amount_inr,
        "user_name": current_user.name,
        "user_email": current_user.email,
    }


@router.post("/verify-payment")
def verify_payment(
    payload: VerifyPaymentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    s = get_settings()
    if not _razorpay_configured():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Razorpay is not configured.")

    is_valid = verify_razorpay_signature(
        payload.razorpay_order_id,
        payload.razorpay_payment_id,
        payload.razorpay_signature,
        s.razorpay_key_secret,
    )
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payment signature. Payment could not be verified.",
        )

    sub = _save_subscription(
        db,
        user=current_user,
        plan="pro",
        status_value="active",
        provider="razorpay",
        order_id=payload.razorpay_order_id,
        payment_id=payload.razorpay_payment_id,
    )
    return {"verified": True, "subscription": sub, "message": "Payment verified! ApplyPilot Pro is now active."}


@router.post("/dev-sandbox-upgrade")
def dev_sandbox_upgrade(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Strictly development/test-only sandbox toggle for testing the Pro UI without real charges."""
    s = get_settings()
    if s.app_env not in {"development", "test"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sandbox upgrade is disabled in production.",
        )
    sub = _save_subscription(
        db,
        user=current_user,
        plan="pro",
        status_value="active_sandbox",
        provider="dev_sandbox",
        order_id="sandbox_order",
        payment_id="sandbox_no_charge",
    )
    return {
        "verified": False,
        "sandbox": True,
        "subscription": sub,
        "message": "Pro UI activated in local development sandbox mode (no real payment was charged).",
    }
