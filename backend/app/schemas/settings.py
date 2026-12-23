"""Notification, settings, and connector status schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    message: str
    notification_type: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    read: bool
    created_at: datetime


class ActivityLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    action: str
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class UserSettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_search_frequency_hours: int
    minimum_match_score: int
    email_notifications_enabled: bool
    auto_prepare_applications: bool
    require_approval_always: bool
    enabled_sources: list[str]
    updated_at: datetime


class UserSettingsUpdate(BaseModel):
    job_search_frequency_hours: Optional[int] = Field(default=None, ge=1, le=168)
    minimum_match_score: Optional[int] = Field(default=None, ge=0, le=100)
    email_notifications_enabled: Optional[bool] = None
    auto_prepare_applications: Optional[bool] = None
    require_approval_always: Optional[bool] = None
    enabled_sources: Optional[list[str]] = None


class ConnectorStatusOut(BaseModel):
    platform: str
    display_name: str
    category: str  # "ats" | "job_board" | "career_feed"
    supports_discovery: bool
    supports_api_apply: bool
    credentials_configured: bool
    is_enabled: bool = True
    saved_config: dict[str, Any] = Field(default_factory=dict)
    automation_policy: str
    setup_instructions: str
    status: str  # "connected" | "public_discovery_only" | "requires_credentials" | "manual_workflow"


class ConnectorConfigUpdate(BaseModel):
    """Per-user connector configuration (API keys are encrypted at rest and never returned)."""

    is_enabled: bool = True
    api_key: Optional[str] = Field(default=None, max_length=500)
    clear_credential: bool = False
    boards: Optional[list[str]] = None
    companies: Optional[list[str]] = None
    feed_urls: Optional[list[str]] = None


class PersonalEmailConfigOut(BaseModel):
    configured: bool
    source: str = "none"  # "user" | "env" | "none"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    from_email: str = ""
    use_tls: bool = True
    has_password: bool = False


class PersonalEmailConfigUpdate(BaseModel):
    smtp_host: str = Field(..., min_length=3, max_length=255)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str = Field(..., min_length=3, max_length=255)
    from_email: Optional[str] = Field(default=None, max_length=255)
    password: Optional[str] = Field(default=None, max_length=500)
    use_tls: bool = True


class PersonalEmailTestRequest(BaseModel):
    to_email: Optional[str] = Field(default=None, max_length=255)
