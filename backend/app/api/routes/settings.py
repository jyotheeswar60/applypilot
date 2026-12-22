"""Settings, connector status, activity audit log, and account deletion routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.connectors.registry import list_connector_statuses
from app.core.database import get_db
from app.core.storage import get_storage
from app.models.activity import ActivityLog
from app.models.application import ApplicationDocument
from app.models.resume import Resume
from app.models.user import User, UserSettings
from app.schemas.auth import MessageResponse
from app.schemas.settings import (
    ActivityLogOut,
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
    _current_user: User = Depends(get_current_user),
) -> list[dict]:
    return list_connector_statuses()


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
