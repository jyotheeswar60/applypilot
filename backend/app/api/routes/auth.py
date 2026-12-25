"""Authentication routes: register, login, logout, me, and password reset."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from html import escape as html_escape
import secrets
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.candidate_profile import CandidateProfileAgent
from app.api.deps import SESSION_COOKIE_NAME, _extract_token, get_current_token_payload, get_current_user
from app.core.access import is_guest_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_field,
    encrypt_field,
    generate_reset_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.activity import ActivityLog, Notification
from app.models.application import Application
from app.models.job import JobMatch
from app.models.resume import CandidateProfile, JobPreference, Resume
from app.models.user import PasswordResetToken, RevokedToken, User, UserSettings
from app.schemas.auth import (
    AuthTokenResponse,
    MessageResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    UserLogin,
    UserOut,
    UserRegister,
)
from app.services.email_service import resolve_smtp_config, send_email_detailed

router = APIRouter(prefix="/auth", tags=["Authentication"])
_profile_agent = CandidateProfileAgent()


def _serialize_user(user: User) -> UserOut:
    guest = is_guest_user(user)
    return UserOut(
        id=user.id,
        name=user.name,
        email=user.email,
        phone=decrypt_field(user.phone),
        is_active=user.is_active,
        is_guest=guest,
        tier="guest" if guest else "registered",
        created_at=user.created_at,
    )


def _set_auth_cookie(response: Response, token: str) -> None:
    cfg = get_settings()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=(cfg.app_env == "production"),
        max_age=cfg.access_token_expire_minutes * 60,
        path="/",
    )


def _migrate_guest_session(db: Session, request: Request, target_user: User) -> dict:
    """Transfer an anonymous guest session's data to a newly registered account (verified token only)."""
    import jwt

    raw_tok = _extract_token(request)
    if not raw_tok:
        return {"migrated": False, "reason": "no_guest_token"}
    try:
        tok_payload = decode_access_token(raw_tok)
    except jwt.PyJWTError:
        return {"migrated": False, "reason": "invalid_guest_token"}

    guest = db.query(User).filter(User.id == tok_payload.get("sub")).first()
    if guest is None or guest.id == target_user.id or not is_guest_user(guest):
        # Strictly refuse migrating data from non-guest accounts
        return {"migrated": False, "reason": "not_a_guest_session"}

    try:
        resumes_moved = db.query(Resume).filter(Resume.user_id == guest.id).update(
            {"user_id": target_user.id}, synchronize_session=False
        )
        matches_moved = db.query(JobMatch).filter(JobMatch.user_id == guest.id).update(
            {"user_id": target_user.id}, synchronize_session=False
        )
        apps_moved = db.query(Application).filter(Application.user_id == guest.id).update(
            {"user_id": target_user.id}, synchronize_session=False
        )
        notifs_moved = db.query(Notification).filter(Notification.user_id == guest.id).update(
            {"user_id": target_user.id}, synchronize_session=False
        )
        db.query(ActivityLog).filter(ActivityLog.user_id == guest.id).update(
            {"user_id": target_user.id}, synchronize_session=False
        )

        # Copy guest candidate profile & preferences into new registered user
        g_prof = db.query(CandidateProfile).filter(CandidateProfile.user_id == guest.id).first()
        if g_prof is not None:
            t_prof = db.query(CandidateProfile).filter(CandidateProfile.user_id == target_user.id).first()
            if t_prof is None:
                g_prof.user_id = target_user.id
            else:
                for col in (
                    "full_name", "email", "phone", "current_city", "summary", "experience_level",
                    "total_experience_years", "notice_period", "availability", "willing_to_relocate",
                    "skills", "education", "experience", "internships", "projects",
                    "certifications", "achievements", "preferences",
                ):
                    val = getattr(g_prof, col)
                    if val:
                        setattr(t_prof, col, val)
                db.delete(g_prof)

        g_pref = db.query(JobPreference).filter(JobPreference.user_id == guest.id).first()
        if g_pref is not None:
            t_pref = db.query(JobPreference).filter(JobPreference.user_id == target_user.id).first()
            if t_pref is None:
                g_pref.user_id = target_user.id
            else:
                for col in ("preferred_roles", "preferred_locations", "salary_min", "salary_max", "employment_type", "work_mode", "notice_period", "willing_to_relocate"):
                    val = getattr(g_pref, col)
                    if val is not None and val != []:
                        setattr(t_pref, col, val)
                db.delete(g_pref)

        db.flush()
        db.delete(guest)
        db.add(
            ActivityLog(
                user_id=target_user.id,
                action="guest_data_migrated",
                details={"resumes": resumes_moved, "matches": matches_moved, "applications": apps_moved, "notifications": notifs_moved},
            )
        )
        db.commit()
        db.refresh(target_user)
        return {"migrated": True, "resumes": resumes_moved, "matches": matches_moved, "applications": apps_moved}
    except Exception:
        # Never block account creation if guest migration hits an edge-case conflict
        db.rollback()
        db.refresh(target_user)
        return {"migrated": False, "reason": "migration_skipped"}


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserRegister,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    normalized_email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Try signing in instead.",
        )

    user = User(
        name=payload.name.strip(),
        email=normalized_email,
        password_hash=hash_password(payload.password),
        phone=encrypt_field(payload.phone.strip()) if payload.phone else None,
        is_active=True,
    )
    db.add(user)
    db.flush()

    db.add(UserSettings(user_id=user.id))
    db.add(
        ActivityLog(
            user_id=user.id,
            action="user_registered",
            details={"email_domain": normalized_email.split("@")[-1]},
        )
    )
    db.commit()
    db.refresh(user)

    # Initialize empty candidate profile & default preferences
    _profile_agent.get_or_create_profile(db, user)
    _profile_agent.get_or_create_preferences(db, user.id)

    # Transfer verified guest session work ONLY with explicit user consent
    if payload.migrate_guest_data:
        _migrate_guest_session(db, request, user)

    token, _jti, expires_at = create_access_token(subject=user.id)
    _set_auth_cookie(response, token)
    return AuthTokenResponse(access_token=token, expires_at=expires_at, user=_serialize_user(user))


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: UserLogin, response: Response, db: Session = Depends(get_db)) -> AuthTokenResponse:
    normalized_email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive.",
        )

    token, _jti, expires_at = create_access_token(subject=user.id)
    db.add(ActivityLog(user_id=user.id, action="user_logged_in", details={}))
    db.commit()
    _set_auth_cookie(response, token)
    return AuthTokenResponse(access_token=token, expires_at=expires_at, user=_serialize_user(user))


class GoogleAuthRequest(BaseModel):
    credential: str = Field(..., min_length=20, max_length=4096)


def _verify_google_id_token(id_token: str, expected_client_id: str) -> dict:
    """Verify a Google Identity Services ID token against Google's tokeninfo endpoint."""
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": id_token},
            )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not contact Google to verify sign-in. Please try again.",
        ) from exc

    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google sign-in token.",
        )

    info = resp.json()
    if info.get("aud") != expected_client_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token audience mismatch.",
        )
    if info.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google token issuer.",
        )
    if str(info.get("email_verified", "")).lower() != "true":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your Google account email must be verified to sign in.",
        )
    if not info.get("email"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account did not return an email address.",
        )
    return info


@router.get("/oauth/config")
def get_oauth_config() -> dict:
    """Return public OAuth client configuration (never returns secrets)."""
    client_id = get_settings().google_client_id.strip()
    return {
        "google_enabled": bool(client_id),
        "google_client_id": client_id or None,
    }


@router.post("/google", response_model=AuthTokenResponse)
def google_sign_in(
    payload: GoogleAuthRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    client_id = get_settings().google_client_id.strip()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is not configured yet. Add GOOGLE_CLIENT_ID in Render Environment settings.",
        )

    info = _verify_google_id_token(payload.credential, client_id)
    email = str(info["email"]).lower().strip()
    name = str(info.get("name") or email.split("@")[0]).strip()[:150]

    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(
            name=name,
            email=email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.add(UserSettings(user_id=user.id))
        db.add(ActivityLog(user_id=user.id, action="user_registered_google", details={}))
        db.commit()
        db.refresh(user)
        _profile_agent.get_or_create_profile(db, user)
        _profile_agent.get_or_create_preferences(db, user.id)
    else:
        if not user.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is inactive.")
        db.add(ActivityLog(user_id=user.id, action="user_logged_in_google", details={}))
        db.commit()

    token, _jti, expires_at = create_access_token(subject=user.id)
    _set_auth_cookie(response, token)
    return AuthTokenResponse(access_token=token, expires_at=expires_at, user=_serialize_user(user))


@router.post("/logout", response_model=MessageResponse)
def logout(
    response: Response,
    token_payload: dict = Depends(get_current_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    jti = token_payload.get("jti")
    exp_ts = token_payload.get("exp")
    if jti and db.query(RevokedToken).filter(RevokedToken.jti == jti).first() is None:
        exp_dt = datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else datetime.now(timezone.utc) + timedelta(hours=1)
        db.add(RevokedToken(jti=jti, expires_at=exp_dt))
    db.add(ActivityLog(user_id=current_user.id, action="user_logged_out", details={}))
    db.commit()
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return MessageResponse(message="Logged out successfully.")


@router.post("/logout-all", response_model=MessageResponse)
def logout_all_devices(
    response: Response,
    token_payload: dict = Depends(get_current_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Revoke the current token and invalidate all previously issued sessions for this user."""
    jti = token_payload.get("jti")
    exp_ts = token_payload.get("exp")
    if jti and db.query(RevokedToken).filter(RevokedToken.jti == jti).first() is None:
        exp_dt = datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else datetime.now(timezone.utc) + timedelta(hours=1)
        db.add(RevokedToken(jti=jti, expires_at=exp_dt))
    # Advance by 1 second so tokens issued within the same integer second are also rejected
    revoke_ts = datetime.now(timezone.utc) + timedelta(seconds=1)
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="logout_all",
            details={"revoked_before": revoke_ts.isoformat()},
            created_at=revoke_ts,
        )
    )
    db.commit()
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return MessageResponse(message="Logged out from all devices. Please sign in again.")


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return _serialize_user(current_user)


def _build_password_reset_url(raw_token: str) -> str:
    """Build the frontend reset password URL. Never emits localhost URLs in production."""
    settings = get_settings()
    base = (settings.frontend_url or "").strip().rstrip("/")
    if settings.app_env == "production" and (not base or "localhost" in base or "127.0.0.1" in base or base.startswith("http://")):
        base = "https://applypilot.online"
    if not base:
        base = "http://localhost:8000"
    page_path = "/web/index.html" if not base.endswith(".html") and "localhost" not in base else ""
    return f"{base}{page_path}?reset_token={quote(raw_token, safe='')}"


def _build_password_reset_email(reset_url: str, expires_minutes: int) -> tuple[str, str]:
    """Return (plain_text_body, html_body) for the password reset email."""
    safe_url = html_escape(reset_url, quote=True)
    text_body = (
        "Reset Your ApplyPilot Password\n\n"
        "We received a request to reset the password for your ApplyPilot account.\n\n"
        f"Reset link (valid for {expires_minutes} minutes, single use):\n{reset_url}\n\n"
        "If you did not request a password reset, you can safely ignore this email. "
        "Your current password will remain unchanged.\n\n"
        "— ApplyPilot Team"
    )
    html_body = f"""<!doctype html>
<html>
  <body style="margin:0;padding:24px;background:#f8fafc;font-family:Arial,Helvetica,sans-serif;color:#1e293b;">
    <table width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden;">
      <tr>
        <td style="background:#312e81;padding:22px 28px;color:#ffffff;">
          <strong style="font-size:20px;letter-spacing:-0.01em;">ApplyPilot</strong>
          <div style="font-size:12px;color:#c7d2fe;margin-top:2px;">Career Automation Platform</div>
        </td>
      </tr>
      <tr>
        <td style="padding:28px;">
          <h1 style="margin:0 0 12px;font-size:20px;color:#0f172a;">Reset Your ApplyPilot Password</h1>
          <p style="margin:0 0 18px;font-size:14px;line-height:1.6;color:#334155;">
            We received a request to reset your ApplyPilot account password. Click the button below to choose a new password.
          </p>
          <p style="margin:24px 0;">
            <a href="{safe_url}" style="display:inline-block;background:#4338ca;color:#ffffff;text-decoration:none;font-weight:700;font-size:14px;padding:12px 24px;border-radius:8px;">
              Reset Password
            </a>
          </p>
          <p style="margin:0 0 12px;font-size:12px;line-height:1.6;color:#64748b;">
            Or copy and paste this link into your browser:<br />
            <a href="{safe_url}" style="color:#4338ca;word-break:break-all;">{safe_url}</a>
          </p>
          <div style="margin-top:18px;padding:12px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;font-size:12px;color:#475569;">
            <strong>Security Notice:</strong> This link expires in <strong>{expires_minutes} minutes</strong> and can only be used once.
          </div>
          <p style="margin:18px 0 0;font-size:12px;color:#64748b;">
            If you did not request a password reset, you can safely ignore this email. Your password will not be changed.
          </p>
        </td>
      </tr>
      <tr>
        <td style="padding:14px 28px;background:#f8fafc;border-top:1px solid #e2e8f0;font-size:11px;color:#94a3b8;">
          © ApplyPilot · Automated security notification
        </td>
      </tr>
    </table>
  </body>
</html>"""
    return text_body, html_body


@router.post("/password-reset/request", response_model=MessageResponse)
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)) -> MessageResponse:
    """Issue a single-use hashed reset token and send an HTML email (generic response prevents enumeration)."""
    settings = get_settings()
    generic_msg = "If that email is registered, a password reset link has been sent. Please check your inbox and spam folder."
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if user is None or not user.is_active or is_guest_user(user):
        return MessageResponse(message=generic_msg)

    # Invalidate older unused reset tokens for this user so only the newest link works
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used.is_(False),
    ).update({"used": True}, synchronize_session=False)

    raw_token, token_digest = generate_reset_token()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.reset_token_expire_minutes)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=token_digest,
            expires_at=expires_at,
        )
    )
    db.add(ActivityLog(user_id=user.id, action="password_reset_requested", details={}))
    db.commit()

    # Send password reset email via global SMTP config (never logs token or URL)
    smtp_cfg = resolve_smtp_config()
    if smtp_cfg is not None:
        reset_url = _build_password_reset_url(raw_token)
        text_body, html_body = _build_password_reset_email(reset_url, settings.reset_token_expire_minutes)
        send_email_detailed(
            to_email=user.email,
            subject="Reset Your ApplyPilot Password",
            body=text_body,
            html_body=html_body,
            smtp_config=smtp_cfg,
        )

    return MessageResponse(
        message=generic_msg,
        reset_token=raw_token if settings.app_env in {"development", "test"} and not settings.smtp_host else None,
    )


@router.get("/password-reset/validate")
def validate_password_reset_token(
    token: str = Query(..., min_length=16, max_length=256),
    db: Session = Depends(get_db),
) -> dict:
    """Validate whether a reset token exists, is unused, and has not expired (exposes zero PII)."""
    digest = hash_token(token.strip())
    reset = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == digest, PasswordResetToken.used.is_(False))
        .first()
    )
    if reset is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset link.")

    exp = reset.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This reset link has expired. Please request a new one.")

    return {"valid": True}


@router.post("/password-reset/confirm", response_model=MessageResponse)
def confirm_password_reset(
    payload: PasswordResetConfirm,
    response: Response,
    db: Session = Depends(get_db),
) -> MessageResponse:
    digest = hash_token(payload.token.strip())
    reset = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == digest, PasswordResetToken.used.is_(False))
        .first()
    )
    if reset is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token.")

    exp = reset.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired. Please request a new one.")

    user = db.query(User).filter(User.id == reset.user_id).first()
    if user is None or not user.is_active or is_guest_user(user):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    user.password_hash = hash_password(payload.new_password)
    # Invalidate ALL unused reset tokens for this user (single-use + no stale links)
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used.is_(False),
    ).update({"used": True}, synchronize_session=False)
    # Revoke ALL existing logged-in sessions for this user
    revoke_ts = datetime.now(timezone.utc) + timedelta(seconds=1)
    db.add(
        ActivityLog(
            user_id=user.id,
            action="logout_all",
            details={"reason": "password_reset"},
            created_at=revoke_ts,
        )
    )
    db.add(ActivityLog(user_id=user.id, action="password_reset_completed", details={}))
    db.commit()
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return MessageResponse(message="Password updated successfully. Please sign in with your new password.")
