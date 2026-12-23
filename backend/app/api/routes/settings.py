"""Settings, connector status, activity audit log, and account deletion routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.connectors.registry import get_all_connectors, list_connector_statuses
from app.core.database import get_db
from app.core.security import encrypt_field
from app.core.storage import get_storage
from app.models.activity import ActivityLog
from app.models.application import ApplicationDocument
from app.models.resume import Resume
from app.models.user import ConnectorConfig, User, UserSettings
from app.schemas.auth import MessageResponse
from app.schemas.settings import (
    ActivityLogOut,
    ConnectorConfigUpdate,
    ConnectorStatusOut,
    UserSettingsOut,
    UserSettingsUpdate,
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
