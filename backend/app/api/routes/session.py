"""Anonymous session routes: zero-login isolated visitor workspaces."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.agents.candidate_profile import CandidateProfileAgent
from app.api.deps import SESSION_COOKIE_NAME, _extract_token, get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, decode_access_token, hash_password
from app.core.storage import get_storage
from app.models.activity import ActivityLog
from app.models.application import ApplicationDocument
from app.models.resume import Resume
from app.models.user import RevokedToken, User, UserSettings

router = APIRouter(prefix="/session", tags=["Anonymous Session"])
_profile_agent = CandidateProfileAgent()

ANON_DOMAIN = "@session.applypilot.local"


def _retention_notice(days: int) -> str:
    return (
        f"No sign-up required. Your resumes, matches, and prepared applications stay isolated in "
        f"this anonymous session for up to {days} days of inactivity. Download your data anytime "
        f"or click Clear All My Data to erase everything immediately. Note: on free hosting with "
        f"local disk storage, uploaded files may reset when the server restarts."
    )


def _session_payload(user: User, token: str | None, expires_at: datetime | None, retention_days: int) -> dict:
    return {
        "session_id": user.id,
        "session_token": token,
        "access_token": token,
        "expires_at": expires_at.isoformat() if expires_at else None,
        "display_name": user.name or "Guest Candidate",
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "retention_days": retention_days,
        "retention_notice": _retention_notice(retention_days),
    }


def _set_session_cookie(response: Response, token: str, retention_days: int) -> None:
    cfg = get_settings()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=(cfg.app_env == "production"),
        max_age=retention_days * 86400,
        path="/",
    )


def _delete_user_storage_and_row(db: Session, user: User) -> None:
    storage = get_storage()
    for r in db.query(Resume).filter(Resume.user_id == user.id).all():
        storage.delete(r.original_file_url)
    for app_obj in user.applications:
        for d in db.query(ApplicationDocument).filter(ApplicationDocument.application_id == app_obj.id).all():
            storage.delete(d.file_url)
    db.delete(user)


@router.post("/init")
def init_anonymous_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    """Return the caller's existing anonymous session or create a new isolated workspace."""
    cfg = get_settings()
    retention_days = max(1, cfg.anonymous_session_retention_days)

    existing_token = _extract_token(request)
    if existing_token:
        try:
            payload = decode_access_token(existing_token)
            jti = payload.get("jti")
            revoked = (
                jti
                and db.query(RevokedToken).filter(RevokedToken.jti == jti).first() is not None
            )
            if not revoked:
                user = (
                    db.query(User)
                    .filter(User.id == payload.get("sub"), User.is_active.is_(True))
                    .first()
                )
                if user is not None:
                    exp_ts = payload.get("exp")
                    exp_dt = datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else None
                    _set_session_cookie(response, existing_token, retention_days)
                    return _session_payload(user, existing_token, exp_dt, retention_days)
        except jwt.PyJWTError:
            pass

    anon_email = f"anon-{uuid.uuid4().hex}{ANON_DOMAIN}"
    user = User(
        name="Guest Candidate",
        email=anon_email,
        password_hash=hash_password(secrets.token_urlsafe(32)),
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(UserSettings(user_id=user.id))
    db.add(ActivityLog(user_id=user.id, action="anonymous_session_created", details={}))
    db.commit()
    db.refresh(user)

    _profile_agent.get_or_create_profile(db, user)
    _profile_agent.get_or_create_preferences(db, user.id)

    token, _jti, expires_at = create_access_token(
        subject=user.id,
        expires_delta=timedelta(days=retention_days),
        extra_claims={"anon": True},
    )
    _set_session_cookie(response, token, retention_days)
    return _session_payload(user, token, expires_at, retention_days)


@router.get("/me")
def get_session_info(current_user: User = Depends(get_current_user)) -> dict:
    """Return safe metadata for the active anonymous session."""
    retention_days = max(1, get_settings().anonymous_session_retention_days)
    return _session_payload(current_user, None, None, retention_days)


@router.delete("/clear")
def clear_my_session_data(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Permanently delete this visitor's resumes, files, applications, and session record."""
    _delete_user_storage_and_row(db, current_user)
    db.commit()
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"message": "All your session data, resumes, and applications have been permanently cleared."}


@router.post("/cleanup")
def cleanup_expired_anonymous_sessions(
    x_cron_secret: str | None = Header(default=None, alias="X-Cron-Secret"),
    db: Session = Depends(get_db),
) -> dict:
    """Cron-protected job deleting anonymous sessions older than the disclosed retention window."""
    cfg = get_settings()
    if not cfg.cron_secret or x_cron_secret != cfg.cron_secret:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or missing cron secret.")

    cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, cfg.anonymous_session_retention_days))
    expired = (
        db.query(User)
        .filter(User.email.like(f"%{ANON_DOMAIN}"), User.created_at < cutoff)
        .all()
    )
    count = len(expired)
    for u in expired:
        _delete_user_storage_and_row(db, u)
    db.commit()
    return {"deleted_sessions": count, "retention_days": cfg.anonymous_session_retention_days}
