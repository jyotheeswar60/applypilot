"""Settings, connector status, activity audit log, and account deletion routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.connectors.registry import get_all_connectors, list_connector_statuses
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import encrypt_field
from app.core.storage import get_storage
from app.models.activity import ActivityLog, Notification
from app.models.application import Application, ApplicationDocument
from app.models.job import Job, JobMatch
from app.models.resume import CandidateProfile, JobPreference, Resume
from app.models.user import ConnectorConfig, User, UserSettings
from app.schemas.auth import MessageResponse
from app.schemas.settings import (
    ActivityLogOut,
    ConnectorConfigUpdate,
    ConnectorStatusOut,
    PersonalEmailConfigOut,
    PersonalEmailConfigUpdate,
    PersonalEmailTestRequest,
    UserSettingsOut,
    UserSettingsUpdate,
)
from app.services.email_service import (
    EMAIL_CONNECTOR_PLATFORM,
    resolve_smtp_config,
    send_email_detailed,
)

router = APIRouter(prefix="/settings", tags=["Settings"])


def _get_or_create_settings(db: Session, user_id: str) -> UserSettings:
    rec = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    if rec is None:
        rec = UserSettings(user_id=user_id)
        db.add(rec)
        db.commit()
        db.refresh(rec)
    return rec


@router.get("", response_model=UserSettingsOut)
def get_settings_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserSettings:
    return _get_or_create_settings(db, current_user.id)


@router.put("", response_model=UserSettingsOut)
def update_settings_route(
    payload: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserSettings:
    rec = _get_or_create_settings(db, current_user.id)
    for field_name, value in payload.model_dump(exclude_unset=True).items():
        setattr(rec, field_name, value)
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="settings_updated",
            details={"fields": list(payload.model_dump(exclude_unset=True).keys())},
        )
    )
    db.commit()
    db.refresh(rec)
    return rec


@router.get("/connectors", response_model=list[ConnectorStatusOut])
def get_connectors_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return list_connector_statuses(db=db, user_id=current_user.id)


@router.put("/connectors/{platform}", response_model=ConnectorStatusOut)
def configure_connector(
    platform: str,
    payload: ConnectorConfigUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    key = platform.lower().strip()
    available = get_all_connectors()
    if key not in available:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown platform '{platform}'. Supported: {sorted(available.keys())}",
        )

    rec = (
        db.query(ConnectorConfig)
        .filter(ConnectorConfig.user_id == current_user.id, ConnectorConfig.platform == key)
        .first()
    )
    if rec is None:
        rec = ConnectorConfig(user_id=current_user.id, platform=key, is_enabled=payload.is_enabled, config_json={})
        db.add(rec)

    rec.is_enabled = payload.is_enabled
    cfg_data = dict(rec.config_json or {})
    if payload.boards is not None:
        cfg_data["boards"] = [b.strip().lower() for b in payload.boards if b.strip()]
    if payload.companies is not None:
        cfg_data["companies"] = [c.strip().lower() for c in payload.companies if c.strip()]
    if payload.feed_urls is not None:
        cfg_data["feed_urls"] = [u.strip() for u in payload.feed_urls if u.strip().startswith(("http://", "https://"))]
    rec.config_json = cfg_data

    if payload.clear_credential:
        rec.encrypted_credential = None
    elif payload.api_key and payload.api_key.strip():
        rec.encrypted_credential = encrypt_field(payload.api_key.strip())

    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="connector_configured",
            details={
                "platform": key,
                "is_enabled": rec.is_enabled,
                "has_credential": bool(rec.encrypted_credential),
            },
        )
    )
    db.commit()
    statuses = list_connector_statuses(db=db, user_id=current_user.id)
    return next(s for s in statuses if s["platform"] == key)


@router.delete("/connectors/{platform}", response_model=MessageResponse)
def disconnect_connector(
    platform: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    key = platform.lower().strip()
    rec = (
        db.query(ConnectorConfig)
        .filter(ConnectorConfig.user_id == current_user.id, ConnectorConfig.platform == key)
        .first()
    )
    if rec is not None:
        db.delete(rec)
        db.add(
            ActivityLog(
                user_id=current_user.id,
                action="connector_disconnected",
                details={"platform": key},
            )
        )
        db.commit()
    return MessageResponse(message=f"Disconnected saved configuration for '{key}'.")


@router.get("/email", response_model=PersonalEmailConfigOut)
def get_personal_email_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PersonalEmailConfigOut:
    """Return non-secret personal SMTP settings (password is NEVER returned)."""
    cfg = resolve_smtp_config(db=db, user_id=current_user.id)
    if cfg is None:
        return PersonalEmailConfigOut(configured=False, source="none")
    return PersonalEmailConfigOut(
        configured=True,
        source=cfg.source,
        smtp_host=cfg.host,
        smtp_port=cfg.port,
        smtp_user=cfg.user,
        from_email=cfg.from_email,
        use_tls=cfg.use_tls,
        has_password=bool(cfg.password),
    )


@router.put("/email", response_model=PersonalEmailConfigOut)
def save_personal_email_settings(
    payload: PersonalEmailConfigUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PersonalEmailConfigOut:
    """Save the user's personal SMTP credentials (encrypted at rest when ENCRYPTION_KEY is set)."""
    rec = (
        db.query(ConnectorConfig)
        .filter(
            ConnectorConfig.user_id == current_user.id,
            ConnectorConfig.platform == EMAIL_CONNECTOR_PLATFORM,
        )
        .first()
    )
    if rec is None:
        rec = ConnectorConfig(
            user_id=current_user.id,
            platform=EMAIL_CONNECTOR_PLATFORM,
            is_enabled=True,
            config_json={},
        )
        db.add(rec)

    rec.is_enabled = True
    rec.config_json = {
        "smtp_host": payload.smtp_host.strip(),
        "smtp_port": payload.smtp_port,
        "smtp_user": payload.smtp_user.strip(),
        "from_email": (payload.from_email or payload.smtp_user).strip(),
        "use_tls": payload.use_tls,
    }
    if payload.password and payload.password.strip():
        rec.encrypted_credential = encrypt_field(payload.password.strip())

    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="personal_email_configured",
            details={"smtp_host": payload.smtp_host.strip(), "smtp_port": payload.smtp_port},
        )
    )
    db.commit()
    return get_personal_email_settings(current_user=current_user, db=db)


@router.delete("/email", response_model=MessageResponse)
def disconnect_personal_email(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    rec = (
        db.query(ConnectorConfig)
        .filter(
            ConnectorConfig.user_id == current_user.id,
            ConnectorConfig.platform == EMAIL_CONNECTOR_PLATFORM,
        )
        .first()
    )
    if rec is not None:
        db.delete(rec)
        db.add(ActivityLog(user_id=current_user.id, action="personal_email_disconnected", details={}))
        db.commit()
    return MessageResponse(message="Personal email settings disconnected.")


@router.post("/email/test", response_model=MessageResponse)
def test_personal_email(
    payload: PersonalEmailTestRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    cfg = resolve_smtp_config(db=db, user_id=current_user.id)
    if cfg is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Save your SMTP / Gmail App Password settings first before sending a test email.",
        )
    target = (payload.to_email or current_user.email).strip()
    sent, err = send_email_detailed(
        to_email=target,
        subject="ApplyPilot — Test Email Connection",
        body=(
            f"Hi {current_user.name},\n\n"
            "Your personal email account is successfully connected to ApplyPilot!\n"
            "You can now receive status alerts and send explicitly approved recruiter emails "
            "with your tailored resume and cover letter attached."
        ),
        smtp_config=cfg,
        reply_to=current_user.email,
    )
    if not sent:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=err or "Failed to send test email.")
    return MessageResponse(message=f"Test email sent successfully to {target}.")


@router.get("/activity", response_model=list[ActivityLogOut])
def list_activity_logs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ActivityLog]:
    return (
        db.query(ActivityLog)
        .filter(ActivityLog.user_id == current_user.id)
        .order_by(ActivityLog.created_at.desc())
        .limit(100)
        .all()
    )


@router.delete("/account", response_model=MessageResponse)
def delete_account(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Permanently delete the authenticated user's account, database records, and stored files."""
    storage = get_storage()
    resumes = db.query(Resume).filter(Resume.user_id == current_user.id).all()
    for r in resumes:
        storage.delete(r.original_file_url)

    for app_obj in current_user.applications:
        docs = db.query(ApplicationDocument).filter(ApplicationDocument.application_id == app_obj.id).all()
        for d in docs:
            storage.delete(d.file_url)

    db.delete(current_user)
    db.commit()
    return MessageResponse(message="Your account and all associated data have been permanently deleted.")


@router.get("/export")
def export_user_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Export all data belonging to the authenticated user (excludes secrets, hashes & API keys)."""
    profile = db.query(CandidateProfile).filter(CandidateProfile.user_id == current_user.id).first()
    prefs = db.query(JobPreference).filter(JobPreference.user_id == current_user.id).first()
    user_set = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    resumes = db.query(Resume).filter(Resume.user_id == current_user.id).all()
    matches = db.query(JobMatch).filter(JobMatch.user_id == current_user.id).all()
    apps = db.query(Application).filter(Application.user_id == current_user.id).all()
    notifs = db.query(Notification).filter(Notification.user_id == current_user.id).all()
    logs = (
        db.query(ActivityLog)
        .filter(ActivityLog.user_id == current_user.id)
        .order_by(ActivityLog.created_at.desc())
        .limit(200)
        .all()
    )

    return {
        "account": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
        },
        "profile": {
            "full_name": profile.full_name,
            "summary": profile.summary,
            "current_city": profile.current_city,
            "skills": profile.skills,
            "education": profile.education,
            "experience": profile.experience,
            "projects": profile.projects,
            "certifications": profile.certifications,
            "achievements": profile.achievements,
        }
        if profile
        else None,
        "preferences": {
            "preferred_roles": prefs.preferred_roles,
            "preferred_locations": prefs.preferred_locations,
            "employment_type": prefs.employment_type,
            "work_mode": prefs.work_mode,
            "notice_period": prefs.notice_period,
            "willing_to_relocate": prefs.willing_to_relocate,
        }
        if prefs
        else None,
        "settings": {
            "job_search_frequency_hours": user_set.job_search_frequency_hours,
            "minimum_match_score": user_set.minimum_match_score,
            "email_notifications_enabled": user_set.email_notifications_enabled,
            "auto_prepare_applications": user_set.auto_prepare_applications,
            "require_approval_always": user_set.require_approval_always,
        }
        if user_set
        else None,
        "resumes": [
            {
                "id": r.id,
                "filename": r.filename,
                "is_primary": r.is_primary,
                "file_size_bytes": r.file_size_bytes,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in resumes
        ],
        "job_matches": [
            {
                "job_id": m.job_id,
                "match_score": m.match_score,
                "matching_skills": m.matching_skills,
                "missing_skills": m.missing_skills,
            }
            for m in matches
        ],
        "applications": [
            {
                "id": a.id,
                "job_id": a.job_id,
                "status": a.status,
                "submission_channel": a.submission_channel,
                "submission_reference": a.submission_reference,
                "notes": a.notes,
                "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
            }
            for a in apps
        ],
        "notifications": [
            {"id": n.id, "type": n.notification_type, "message": n.message, "read": n.read}
            for n in notifs
        ],
        "recent_activity": [
            {"action": l.action, "created_at": l.created_at.isoformat() if l.created_at else None}
            for l in logs
        ],
    }


@router.get("/me/roles")
def get_my_roles(current_user: User = Depends(get_current_user)) -> dict:
    cfg = get_settings()
    return {"is_admin": current_user.email.lower().strip() in cfg.admin_email_set}


@router.get("/admin/overview")
def get_admin_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Aggregate read-only system metrics for allowlisted admins (zero candidate PII/resumes exposed)."""
    cfg = get_settings()
    if current_user.email.lower().strip() not in cfg.admin_email_set:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )

    total_users = db.query(User).count()
    active_users = db.query(User).filter(User.is_active.is_(True)).count()
    total_jobs = db.query(Job).count()
    active_jobs = db.query(Job).filter(Job.is_active.is_(True)).count()
    apps = db.query(Application.status).all()
    by_status: dict[str, int] = {}
    for (st,) in apps:
        by_status[st] = by_status.get(st, 0) + 1

    return {
        "environment": cfg.app_env,
        "ai_mode": "openai" if cfg.is_openai_configured else "deterministic_fallback",
        "database_status": "connected",
        "total_users": total_users,
        "active_users": active_users,
        "total_jobs": total_jobs,
        "active_jobs": active_jobs,
        "total_applications": len(apps),
        "applications_by_status": by_status,
        "failed_submissions": by_status.get("submission_failed", 0),
        "configured_connectors": len(get_all_connectors()),
    }
