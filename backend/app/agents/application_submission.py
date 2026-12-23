"""Agent 8: Application Submission Agent.

Enforces ALL mandatory safety invariants before submission:
1. Must have an explicit, non-invalidated user approval record (`approved=True`).
2. The SHA-256 content hash at approval time MUST exactly match the current content hash.
3. No duplicate submission allowed (`status != submitted`).
4. Vacancy must still be active.
5. Connector must be authorized; otherwise honestly fall back to manual application link.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.connectors.base import ConnectorSubmissionPayload
from app.connectors.registry import get_connector
from app.core.security import compute_application_content_hash, decrypt_field
from app.core.storage import get_storage
from app.models.activity import ActivityLog, Notification
from app.models.application import (
    Application,
    ApplicationApproval,
    ApplicationDocument,
    ApplicationStatus,
)
from app.models.job import Job
from app.models.resume import CandidateProfile
from app.schemas.application import SubmissionResult
from app.services.document_generator import generate_resume_pdf


class SubmissionBlockedError(RuntimeError):
    """Raised when a safety gate blocks automated submission."""


class ApplicationSubmissionAgent:
    """Agent 8: Safely submits explicitly approved applications through authorized connectors."""

    def __init__(self, connectors: dict | None = None) -> None:
        self._connectors = connectors

    def _resolve_connector(self, source: str, db: Session | None = None, user_id: str | None = None):  # type: ignore[no-untyped-def]
        if self._connectors is not None:
            return self._connectors.get(source)
        return get_connector(source, db=db, user_id=user_id)

    def verify_approval_integrity(self, db: Session, application: Application) -> ApplicationApproval:
        """Verify explicit approval exists and content has NOT changed since approval."""
        latest_approval = (
            db.query(ApplicationApproval)
            .filter(
                ApplicationApproval.application_id == application.id,
                ApplicationApproval.approved.is_(True),
                ApplicationApproval.invalidated.is_(False),
            )
            .order_by(ApplicationApproval.created_at.desc())
            .first()
        )
        if latest_approval is None:
            raise SubmissionBlockedError(
                "Submission blocked: this application does not have a valid user approval."
            )

        actual_hash = compute_application_content_hash(
            job_id=application.job_id,
            resume_content=application.tailored_resume_data,
            cover_letter_content=application.cover_letter_text,
            screening_answers=application.screening_answers,
        )
        if actual_hash != latest_approval.content_hash:
            latest_approval.invalidated = True
            latest_approval.invalidation_reason = "Application content changed after approval."
            application.status = ApplicationStatus.WAITING_FOR_APPROVAL
            application.current_content_hash = actual_hash
            db.commit()
            raise SubmissionBlockedError(
                "Submission blocked: application content changed after approval. Please review and approve again."
            )
        return latest_approval

    def submit_approved(self, db: Session, application: Application) -> SubmissionResult:
        """Validate all gates and submit via authorized integration or return manual handoff."""
        if application.status == ApplicationStatus.SUBMITTED:
            raise SubmissionBlockedError("Duplicate submission prevented: application is already submitted.")

        self.verify_approval_integrity(db, application)

        job: Job | None = db.query(Job).filter(Job.id == application.job_id).first()
        if job is None or not job.is_active:
            application.status = ApplicationStatus.SUBMISSION_FAILED
            application.submission_error = "Job posting is no longer active or available."
            db.commit()
            return SubmissionResult(
                application_id=application.id,
                status=application.status,
                channel="none",
                submitted=False,
                message="Job vacancy is no longer active.",
            )

        connector = self._resolve_connector(job.source, db=db, user_id=application.user_id)
        manual_url = job.apply_url or job.job_url
        if connector is None or not connector.supports_api_apply or not connector.credentials_configured():
            application.status = ApplicationStatus.MANUAL_ACTION_REQUIRED
            application.submission_channel = "manual_fallback"
            application.submission_error = None
            db.add(
                Notification(
                    user_id=application.user_id,
                    notification_type="manual_action_required",
                    message=(
                        f"Approved! Complete your application for {job.title} at {job.company} "
                        f"directly on {job.source.title()} using your prepared documents."
                    ),
                    metadata_json={"application_id": application.id, "apply_url": manual_url},
                )
            )
            db.add(
                ActivityLog(
                    user_id=application.user_id,
                    action="application_manual_handoff",
                    details={"application_id": application.id, "job_id": job.id, "source": job.source},
                )
            )
            db.commit()
            return SubmissionResult(
                application_id=application.id,
                status=application.status,
                channel="manual_fallback",
                submitted=False,
                manual_apply_url=manual_url,
                message=(
                    f"{job.source.title()} does not have authorized automated submission enabled. "
                    "Open the original application URL and attach your prepared resume & cover letter."
                ),
            )

        # Load resume bytes (or regenerate PDF on the fly from approved snapshot)
        resume_bytes: bytes | None = None
        if application.resume_version_id:
            doc_rec = (
                db.query(ApplicationDocument)
                .filter(ApplicationDocument.id == application.resume_version_id)
                .first()
            )
            if doc_rec:
                try:
                    resume_bytes = get_storage().read_bytes(doc_rec.file_url)
                except FileNotFoundError:
                    resume_bytes = None
        if resume_bytes is None:
            resume_bytes = generate_resume_pdf(application.tailored_resume_data or {})

        profile = db.query(CandidateProfile).filter(CandidateProfile.user_id == application.user_id).first()
        full_name = (profile.full_name if profile else None) or application.tailored_resume_data.get("full_name") or "Candidate"
        email = (profile.email if profile else None) or application.tailored_resume_data.get("email") or ""
        phone = decrypt_field(profile.phone) if profile else application.tailored_resume_data.get("phone")

        payload = ConnectorSubmissionPayload(
            job_external_id=job.external_id,
            job_url=job.job_url,
            apply_url=job.apply_url,
            full_name=full_name,
            email=email,
            phone=phone,
            resume_filename=f"{full_name.replace(' ', '_')}_Resume.pdf",
            resume_bytes=resume_bytes,
            cover_letter_text=application.cover_letter_text,
            screening_answers=application.screening_answers or {},
            metadata=job.raw_metadata or {},
        )
        result = connector.submit_application(payload)
        application.submission_channel = result.channel

        if result.submitted:
            application.status = ApplicationStatus.SUBMITTED
            application.submission_reference = result.reference
            application.submitted_at = datetime.now(timezone.utc)
            application.submission_error = None
            notif_msg = f"Application submitted to {job.company} for {job.title} (ref: {result.reference})."
            notif_type = "application_submitted"
        else:
            application.status = (
                ApplicationStatus.MANUAL_ACTION_REQUIRED
                if result.channel == "manual_fallback"
                else ApplicationStatus.SUBMISSION_FAILED
            )
            application.submission_error = result.error
            notif_msg = f"Submission to {job.company} ({job.title}) needs attention: {result.message}"
            notif_type = "submission_failed"

        db.add(
            Notification(
                user_id=application.user_id,
                notification_type=notif_type,
                message=notif_msg,
                metadata_json={"application_id": application.id, "reference": result.reference},
            )
        )
        db.add(
            ActivityLog(
                user_id=application.user_id,
                action="application_submission_attempt",
                details={
                    "application_id": application.id,
                    "submitted": result.submitted,
                    "channel": result.channel,
                    "reference": result.reference,
                },
            )
        )
        db.commit()
        return SubmissionResult(
            application_id=application.id,
            status=application.status,
            channel=result.channel,
            submitted=result.submitted,
            submission_reference=result.reference,
            manual_apply_url=result.manual_apply_url,
            message=result.message,
        )
