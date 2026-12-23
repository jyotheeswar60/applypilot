"""Agent 9: Application Tracking Agent.

Tracks application lifecycle statuses, records manual updates, emits notifications,
and maintains audit logs.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.activity import ActivityLog, Notification
from app.models.application import Application, ApplicationStatus
from app.models.user import User, UserSettings
from app.services.email_service import send_email_notification


class ApplicationTrackingAgent:
    """Agent 9: Manages status tracking and user notifications across the lifecycle."""

    def update_status(
        self,
        db: Session,
        *,
        application: Application,
        new_status: str,
        notes: str | None = None,
        submission_reference: str | None = None,
    ) -> Application:
        normalized = (new_status or "").strip().lower()
        if normalized not in ApplicationStatus.ALL:
            raise ValueError(
                f"Invalid application status '{new_status}'. Allowed: {sorted(ApplicationStatus.ALL)}"
            )

        previous = application.status
        application.status = normalized
        if notes is not None:
            application.notes = notes
        if submission_reference is not None:
            application.submission_reference = submission_reference

        db.add(
            ActivityLog(
                user_id=application.user_id,
                action="application_status_updated",
                details={
                    "application_id": application.id,
                    "from": previous,
                    "to": normalized,
                },
            )
        )

        if normalized in {
            ApplicationStatus.INTERVIEW_INVITATION,
            ApplicationStatus.OFFER_RECEIVED,
            ApplicationStatus.REJECTED,
        }:
            job_label = application.job.title if application.job else application.job_id
            company_label = application.job.company if application.job else "Company"
            msg = f"Update: {company_label} — {job_label} status changed to {normalized.replace('_', ' ').title()}."
            db.add(
                Notification(
                    user_id=application.user_id,
                    notification_type=normalized,
                    message=msg,
                    metadata_json={"application_id": application.id, "status": normalized},
                )
            )
            # Send optional SMTP email if user opted in and SMTP is configured
            settings = db.query(UserSettings).filter(UserSettings.user_id == application.user_id).first()
            if settings is None or settings.email_notifications_enabled:
                user = db.query(User).filter(User.id == application.user_id).first()
                if user and user.email:
                    send_email_notification(
                        to_email=user.email,
                        subject=f"Application Update: {company_label}",
                        body=msg,
                        db=db,
                        user_id=application.user_id,
                    )

        db.commit()
        db.refresh(application)
        return application
