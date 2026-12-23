"""Application, approval workflow, document, and tracking schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.job import JobOut


class ApplicationPrepareRequest(BaseModel):
    job_id: str
    additional_questions: list[str] = Field(default_factory=list)


class ScreeningAnswerItem(BaseModel):
    question: str
    answer: Optional[str] = None
    verified: bool = False
    needs_user_input: bool = False
    reason: Optional[str] = None


class ApplicationDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_type: str
    version: int
    content_hash: str
    created_at: datetime


class ApplicationApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    approved: bool
    approved_at: Optional[datetime] = None
    content_hash: str
    invalidated: bool
    invalidation_reason: Optional[str] = None
    reviewer_note: Optional[str] = None
    created_at: datetime


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    job_id: str
    status: str
    resume_version_id: Optional[str] = None
    cover_letter_id: Optional[str] = None
    tailored_resume_data: dict[str, Any] = Field(default_factory=dict)
    cover_letter_text: str = ""
    screening_answers: dict[str, Any] = Field(default_factory=dict)
    current_content_hash: str = ""
    submission_channel: Optional[str] = None
    submission_reference: Optional[str] = None
    submission_error: Optional[str] = None
    ai_mode: str = "deterministic_fallback"
    notes: Optional[str] = None
    submitted_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    job: Optional[JobOut] = None
    match_score: Optional[int] = None
    matching_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    latest_approval: Optional[ApplicationApprovalOut] = None
    documents: list[ApplicationDocumentOut] = Field(default_factory=list)
    has_unverified_answers: bool = False


class ApplicationContentUpdate(BaseModel):
    """Edit resume, cover letter, or screening answers. Triggers approval invalidation if changed."""

    tailored_resume_data: Optional[dict[str, Any]] = None
    cover_letter_text: Optional[str] = Field(default=None, max_length=15000)
    screening_answers: Optional[dict[str, Any]] = None
    notes: Optional[str] = Field(default=None, max_length=2000)


class ApplicationApproveRequest(BaseModel):
    expected_content_hash: Optional[str] = Field(
        default=None,
        description="Optional optimistic lock hash to guarantee the reviewed snapshot matches what is approved.",
    )
    reviewer_note: Optional[str] = Field(default=None, max_length=1000)
    auto_submit: bool = Field(
        default=True,
        description="If true, immediately attempt submission via authorized connector (or queue manual fallback).",
    )


class ApplicationRejectRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=1000)


class ApplicationStatusUpdate(BaseModel):
    status: str
    notes: Optional[str] = Field(default=None, max_length=2000)
    submission_reference: Optional[str] = Field(default=None, max_length=255)


class SubmissionResult(BaseModel):
    application_id: str
    status: str
    channel: str
    submitted: bool
    submission_reference: Optional[str] = None
    manual_apply_url: Optional[str] = None
    message: str


class BatchPrepareRequest(BaseModel):
    """Prepare tailored applications for all active matched jobs in a location."""

    location: Optional[str] = Field(default=None, max_length=150)
    min_score: int = Field(default=0, ge=0, le=100)
    limit: int = Field(default=50, ge=1, le=200)


class BatchPrepareResponse(BaseModel):
    location: str
    total_matching_jobs: int
    prepared_count: int
    skipped_existing_count: int
    applications: list[ApplicationOut]


class BatchApproveRequest(BaseModel):
    """Explicit user approval to submit selected (or all waiting) prepared applications."""

    application_ids: list[str] = Field(default_factory=list)
    approve_all_pending: bool = Field(default=False)
    reviewer_note: Optional[str] = Field(default=None, max_length=1000)


class BatchApproveItemResult(BaseModel):
    application_id: str
    job_title: str
    company: str
    location: str
    source: str
    status: str
    channel: str
    submitted: bool
    submission_reference: Optional[str] = None
    manual_apply_url: Optional[str] = None
    message: str


class BatchApproveResponse(BaseModel):
    total_requested: int
    submitted_count: int
    manual_action_count: int
    failed_count: int
    skipped_count: int
    results: list[BatchApproveItemResult]


class ApplicationSummaryResponse(BaseModel):
    total_applications: int
    submitted_count: int
    manual_action_count: int
    waiting_for_approval_count: int
    approved_count: int
    failed_count: int
    interview_count: int
    offer_count: int
    rejected_count: int
    withdrawn_count: int
    by_source: dict[str, int]
    by_location: dict[str, int]


class SendApplicationEmailRequest(BaseModel):
    """Explicitly approved personal email sent to a recruiter with tailored documents."""

    to_email: str = Field(..., min_length=5, max_length=255)
    subject: str = Field(..., min_length=3, max_length=250)
    body: str = Field(..., min_length=10, max_length=15000)
    attach_resume: bool = True
    attach_cover_letter: bool = True
    confirm_send: bool = Field(
        default=False,
        description="Must be true to confirm the user personally reviewed and approved sending this email.",
    )


class SendApplicationEmailResponse(BaseModel):
    application_id: str
    sent: bool
    to_email: str
    status: str
    message: str


class AutopilotRequest(BaseModel):
    """One-click Auto-Pilot: discover -> match -> prepare -> (if explicitly authorized) submit."""

    query: str = Field(default="", max_length=200)
    location: str = Field(default="India", max_length=150)
    min_score: int = Field(default=60, ge=0, le=100)
    max_applications: int = Field(default=15, ge=1, le=50)
    auto_apply_approved: bool = Field(
        default=False,
        description="Must be explicitly true for Auto-Pilot to approve & submit via authorized ATS APIs.",
    )


class AutopilotResponse(BaseModel):
    query: str
    location: str
    min_score: int
    jobs_discovered: int
    new_jobs_added: int
    jobs_matched: int
    applications_prepared: int
    submitted_count: int
    manual_ready_count: int
    waiting_approval_count: int
    failed_count: int
    results: list[BatchApproveItemResult]
    message: str
