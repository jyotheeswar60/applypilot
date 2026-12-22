"""SQLAlchemy ORM models registry."""

from app.models.activity import ActivityLog, Notification
from app.models.application import (
    Application,
    ApplicationApproval,
    ApplicationDocument,
    ApplicationStatus,
)
from app.models.job import Job, JobMatch
from app.models.resume import CandidateProfile, JobPreference, Resume
from app.models.user import ConnectorConfig, PasswordResetToken, RevokedToken, User, UserSettings

__all__ = [
    "User",
    "UserSettings",
    "ConnectorConfig",
    "RevokedToken",
    "PasswordResetToken",
    "Resume",
    "CandidateProfile",
    "JobPreference",
    "Job",
    "JobMatch",
    "Application",
    "ApplicationApproval",
    "ApplicationDocument",
    "ApplicationStatus",
    "Notification",
    "ActivityLog",
]
