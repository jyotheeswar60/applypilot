"""ORM models for applications, approvals, and generated document versions."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class ApplicationStatus:
    PREPARED = "prepared"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    APPROVED = "approved"
    SUBMITTED = "submitted"
    MANUAL_ACTION_REQUIRED = "manual_action_required"
    SUBMISSION_FAILED = "submission_failed"
    INTERVIEW_INVITATION = "interview_invitation"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    OFFER_RECEIVED = "offer_received"

    ALL = {
        PREPARED,
        WAITING_FOR_APPROVAL,
        APPROVED,
        SUBMITTED,
        MANUAL_ACTION_REQUIRED,
        SUBMISSION_FAILED,
        INTERVIEW_INVITATION,
        REJECTED,
        WITHDRAWN,
        OFFER_RECEIVED,
    }


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_user_job_application"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(50), index=True, default=ApplicationStatus.WAITING_FOR_APPROVAL, nullable=False
    )
    resume_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    cover_letter_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    tailored_resume_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    cover_letter_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    screening_answers: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    current_content_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    submission_channel: Mapped[str | None] = mapped_column(String(60), nullable=True)
    submission_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    submission_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_mode: Mapped[str] = mapped_column(String(50), default="deterministic_fallback", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    user = relationship("User", back_populates="applications")
    job = relationship("Job", back_populates="applications")
    approvals = relationship(
        "ApplicationApproval",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="desc(ApplicationApproval.created_at)",
    )
    documents = relationship(
        "ApplicationDocument",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="desc(ApplicationDocument.version)",
    )


class ApplicationApproval(Base):
    __tablename__ = "application_approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    application_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False
    )
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    invalidated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    invalidation_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reviewer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    application = relationship("Application", back_populates="approvals")


class ApplicationDocument(Base):
    __tablename__ = "application_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    application_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_type: Mapped[str] = mapped_column(String(60), nullable=False)  # resume_pdf, resume_docx, cover_letter_pdf, cover_letter_docx
    file_url: Mapped[str] = mapped_column(String(500), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    application = relationship("Application", back_populates="documents")
