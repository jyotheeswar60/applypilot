"""Application preparation, editing (with auto-invalidation), approval, submission, and tracking routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.application_preparation import ApplicationPreparationAgent
from app.agents.application_submission import ApplicationSubmissionAgent, SubmissionBlockedError
from app.agents.application_tracking import ApplicationTrackingAgent
from app.agents.candidate_profile import CandidateProfileAgent
from app.agents.cover_letter import CoverLetterAgent
from app.agents.job_discovery import JobDiscoveryAgent
from app.agents.job_matching import JobMatchingAgent
from app.agents.resume_optimization import ResumeOptimizationAgent
from app.api.deps import get_current_user
from app.core.access import require_registered_user
from app.connectors.registry import get_all_connectors, get_user_connector_search_extras
from app.core.database import get_db
from app.core.security import compute_application_content_hash
from app.core.storage import get_storage
from app.models.activity import ActivityLog, Notification
from app.models.application import (
    Application,
    ApplicationApproval,
    ApplicationDocument,
    ApplicationStatus,
)
from app.models.job import Job, JobMatch
from app.models.user import User
from app.connectors.base import location_matches
from app.schemas.application import (
    ApplicationApprovalOut,
    ApplicationApproveRequest,
    ApplicationContentUpdate,
    ApplicationDocumentOut,
    ApplicationOut,
    ApplicationPrepareRequest,
    ApplicationRejectRequest,
    ApplicationStatusUpdate,
    ApplicationSummaryResponse,
    AutopilotRequest,
    AutopilotResponse,
    BatchApproveItemResult,
    BatchApproveRequest,
    BatchApproveResponse,
    BatchPrepareRequest,
    BatchPrepareResponse,
    SendApplicationEmailRequest,
    SendApplicationEmailResponse,
    SubmissionResult,
)
from app.services.email_service import resolve_smtp_config, send_email_detailed
from app.schemas.job import JobOut, JobSearchRequest
from app.services.document_generator import (
    generate_cover_letter_docx,
    generate_cover_letter_pdf,
    generate_resume_docx,
    generate_resume_pdf,
)

router = APIRouter(prefix="/applications", tags=["Applications & Approval"])

_profile_agent = CandidateProfileAgent()
_matching_agent = JobMatchingAgent()
_resume_opt_agent = ResumeOptimizationAgent()
_cover_letter_agent = CoverLetterAgent()
_prep_agent = ApplicationPreparationAgent()
_submission_agent = ApplicationSubmissionAgent()
_tracking_agent = ApplicationTrackingAgent()


def _serialize_application(db: Session, app_obj: Application) -> ApplicationOut:
    match = (
        db.query(JobMatch)
        .filter(JobMatch.user_id == app_obj.user_id, JobMatch.job_id == app_obj.job_id)
        .first()
    )
    latest_approval = (
        db.query(ApplicationApproval)
        .filter(ApplicationApproval.application_id == app_obj.id)
        .order_by(ApplicationApproval.created_at.desc())
        .first()
    )
    docs = (
        db.query(ApplicationDocument)
        .filter(ApplicationDocument.application_id == app_obj.id)
        .order_by(ApplicationDocument.version.desc())
        .all()
    )
    items = (app_obj.screening_answers or {}).get("items", [])
    has_unverified = any(bool(item.get("needs_user_input")) for item in items if isinstance(item, dict))

    return ApplicationOut(
        id=app_obj.id,
        user_id=app_obj.user_id,
        job_id=app_obj.job_id,
        status=app_obj.status,
        resume_version_id=app_obj.resume_version_id,
        cover_letter_id=app_obj.cover_letter_id,
        tailored_resume_data=app_obj.tailored_resume_data or {},
        cover_letter_text=app_obj.cover_letter_text or "",
        screening_answers=app_obj.screening_answers or {},
        current_content_hash=app_obj.current_content_hash or "",
        submission_channel=app_obj.submission_channel,
        submission_reference=app_obj.submission_reference,
        submission_error=app_obj.submission_error,
        ai_mode=app_obj.ai_mode,
        notes=app_obj.notes,
        submitted_at=app_obj.submitted_at,
        created_at=app_obj.created_at,
        updated_at=app_obj.updated_at,
        job=JobOut.model_validate(app_obj.job) if app_obj.job else None,
        match_score=match.match_score if match else None,
        matching_skills=match.matching_skills if match else [],
        missing_skills=match.missing_skills if match else [],
        latest_approval=ApplicationApprovalOut.model_validate(latest_approval) if latest_approval else None,
        documents=[ApplicationDocumentOut.model_validate(d) for d in docs],
        has_unverified_answers=has_unverified,
    )


def _persist_document_bundle(
    db: Session,
    application: Application,
    user_id: str,
    version: int,
    content_hash: str,
) -> tuple[str, str]:
    storage = get_storage()
    candidate_name = (application.tailored_resume_data or {}).get("full_name") or "Candidate"

    resume_pdf = generate_resume_pdf(application.tailored_resume_data or {})
    resume_docx = generate_resume_docx(application.tailored_resume_data or {})
    cl_pdf = generate_cover_letter_pdf(application.cover_letter_text or "", candidate_name)
    cl_docx = generate_cover_letter_docx(application.cover_letter_text or "", candidate_name)

    specs = [
        ("resume_pdf", f"resume_v{version}.pdf", resume_pdf, "application/pdf"),
        ("resume_docx", f"resume_v{version}.docx", resume_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        ("cover_letter_pdf", f"cover_letter_v{version}.pdf", cl_pdf, "application/pdf"),
        ("cover_letter_docx", f"cover_letter_v{version}.docx", cl_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ]
    resume_pdf_id = ""
    cl_pdf_id = ""
    for doc_type, fname, content, ctype in specs:
        ref = storage.save_bytes(
            user_id=user_id,
            category=f"applications/{application.id}",
            filename=fname,
            content=content,
            content_type=ctype,
        )
        doc_rec = ApplicationDocument(
            application_id=application.id,
            document_type=doc_type,
            file_url=ref,
            version=version,
            content_hash=content_hash,
        )
        db.add(doc_rec)
        db.flush()
        if doc_type == "resume_pdf":
            resume_pdf_id = doc_rec.id
        elif doc_type == "cover_letter_pdf":
            cl_pdf_id = doc_rec.id
    return resume_pdf_id, cl_pdf_id


def _get_owned_application(db: Session, application_id: str, user_id: str) -> Application:
    app_obj = (
        db.query(Application)
        .filter(Application.id == application_id, Application.user_id == user_id)
        .first()
    )
    if app_obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
    return app_obj


def _create_prepared_application(
    db: Session,
    *,
    current_user: User,
    job: Job,
    additional_questions: list[str] | None = None,
) -> tuple[Application, bool]:
    """Return (Application, is_new). Reuses an existing application if already created for this user+job."""
    existing = (
        db.query(Application)
        .filter(Application.user_id == current_user.id, Application.job_id == job.id)
        .first()
    )
    if existing is not None:
        return existing, False

    profile = _profile_agent.serialize_profile(_profile_agent.get_or_create_profile(db, current_user))
    prefs_obj = _profile_agent.get_or_create_preferences(db, current_user.id)
    prefs = {
        "preferred_roles": prefs_obj.preferred_roles,
        "preferred_locations": prefs_obj.preferred_locations,
        "salary_min": prefs_obj.salary_min,
        "salary_max": prefs_obj.salary_max,
        "employment_type": prefs_obj.employment_type,
        "work_mode": prefs_obj.work_mode,
        "notice_period": prefs_obj.notice_period,
        "willing_to_relocate": prefs_obj.willing_to_relocate,
    }

    match = (
        db.query(JobMatch)
        .filter(JobMatch.user_id == current_user.id, JobMatch.job_id == job.id)
        .first()
    )
    if match is None:
        match = _matching_agent.score_and_save(
            db, user_id=current_user.id, profile=profile, preferences=prefs, job=job
        )

    tailored_resume, mode_r = _resume_opt_agent.optimize(
        profile=profile, job=job, matched_skills=match.matching_skills or []
    )
    cover_letter, mode_c = _cover_letter_agent.generate(
        profile=profile, job=job, matched_skills=match.matching_skills or []
    )
    screening_answers, mode_s = _prep_agent.prepare_answers(
        profile=profile,
        preferences=prefs,
        job=job,
        questions=additional_questions or [],
    )
    ai_mode = "openai" if "openai" in {mode_r, mode_c, mode_s} else "deterministic_fallback"

    content_hash = compute_application_content_hash(
        job_id=job.id,
        resume_content=tailored_resume,
        cover_letter_content=cover_letter,
        screening_answers=screening_answers,
    )

    app_obj = Application(
        user_id=current_user.id,
        job_id=job.id,
        status=ApplicationStatus.WAITING_FOR_APPROVAL,
        tailored_resume_data=tailored_resume,
        cover_letter_text=cover_letter,
        screening_answers=screening_answers,
        current_content_hash=content_hash,
        ai_mode=ai_mode,
    )
    db.add(app_obj)
    db.flush()

    res_doc_id, cl_doc_id = _persist_document_bundle(db, app_obj, current_user.id, version=1, content_hash=content_hash)
    app_obj.resume_version_id = res_doc_id
    app_obj.cover_letter_id = cl_doc_id

    db.add(
        Notification(
            user_id=current_user.id,
            notification_type="approval_required",
            message=f"Application prepared for {job.title} at {job.company}. Please review and approve before submission.",
            metadata_json={"application_id": app_obj.id, "job_id": job.id},
        )
    )
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="application_prepared",
            details={"application_id": app_obj.id, "job_id": job.id, "ai_mode": ai_mode},
        )
    )
    db.commit()
    db.refresh(app_obj)
    return app_obj, True


@router.post("/prepare", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED)
def prepare_application(
    payload: ApplicationPrepareRequest,
    current_user: User = Depends(require_registered_user),
    db: Session = Depends(get_db),
) -> ApplicationOut:
    job = db.query(Job).filter(Job.id == payload.job_id).first()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    app_obj, _is_new = _create_prepared_application(
        db, current_user=current_user, job=job, additional_questions=payload.additional_questions
    )
    return _serialize_application(db, app_obj)


@router.post("/prepare-batch", response_model=BatchPrepareResponse, status_code=status.HTTP_201_CREATED)
def prepare_applications_batch(
    payload: BatchPrepareRequest,
    current_user: User = Depends(require_registered_user),
    db: Session = Depends(get_db),
) -> BatchPrepareResponse:
    """Prepare tailored applications for all active matched jobs in a location.

    All prepared applications land in `waiting_for_approval` so the user explicitly approves before submission.
    """
    loc_query = (payload.location or "").strip()
    matches = (
        db.query(JobMatch)
        .join(Job, Job.id == JobMatch.job_id)
        .filter(
            JobMatch.user_id == current_user.id,
            Job.is_active.is_(True),
            JobMatch.match_score >= payload.min_score,
        )
        .order_by(JobMatch.match_score.desc())
        .all()
    )
    filtered = [m for m in matches if location_matches(loc_query, m.job.location)][: payload.limit]

    prepared_apps: list[Application] = []
    prepared_count = 0
    skipped_existing = 0
    for m in filtered:
        app_obj, is_new = _create_prepared_application(db, current_user=current_user, job=m.job)
        if is_new:
            prepared_count += 1
            prepared_apps.append(app_obj)
        else:
            skipped_existing += 1

    return BatchPrepareResponse(
        location=loc_query or "All Locations",
        total_matching_jobs=len(filtered),
        prepared_count=prepared_count,
        skipped_existing_count=skipped_existing,
        applications=[_serialize_application(db, a) for a in prepared_apps],
    )


@router.post("/approve-batch", response_model=BatchApproveResponse)
def approve_and_apply_batch(
    payload: BatchApproveRequest,
    current_user: User = Depends(require_registered_user),
    db: Session = Depends(get_db),
) -> BatchApproveResponse:
    """Explicitly approve and attempt submission for selected (or all pending) applications.

    Each application is locked with its SHA-256 content hash prior to submission and routed
    only through authorized APIs (falling back honestly to manual handoff links where required).
    """
    q = db.query(Application).filter(Application.user_id == current_user.id)
    if payload.approve_all_pending:
        targets = q.filter(
            Application.status.in_([ApplicationStatus.PREPARED, ApplicationStatus.WAITING_FOR_APPROVAL])
        ).all()
    elif payload.application_ids:
        targets = q.filter(Application.id.in_(payload.application_ids)).all()
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide application_ids or set approve_all_pending=true.",
        )

    results: list[BatchApproveItemResult] = []
    submitted_count = 0
    manual_count = 0
    failed_count = 0
    skipped_count = 0

    for app_obj in targets:
        job = app_obj.job
        job_title = job.title if job else "Role"
        company = job.company if job else "Company"
        location = job.location if job else ""
        source = job.source if job else "unknown"

        if app_obj.status == ApplicationStatus.SUBMITTED:
            skipped_count += 1
            results.append(
                BatchApproveItemResult(
                    application_id=app_obj.id,
                    job_title=job_title,
                    company=company,
                    location=location,
                    source=source,
                    status=app_obj.status,
                    channel=app_obj.submission_channel or "already_submitted",
                    submitted=True,
                    submission_reference=app_obj.submission_reference,
                    message="Already submitted earlier (duplicate skipped).",
                )
            )
            continue

        computed_hash = compute_application_content_hash(
            job_id=app_obj.job_id,
            resume_content=app_obj.tailored_resume_data,
            cover_letter_content=app_obj.cover_letter_text,
            screening_answers=app_obj.screening_answers,
        )
        app_obj.current_content_hash = computed_hash
        app_obj.status = ApplicationStatus.APPROVED
        db.add(
            ApplicationApproval(
                application_id=app_obj.id,
                approved=True,
                approved_at=datetime.now(timezone.utc),
                content_hash=computed_hash,
                invalidated=False,
                reviewer_note=payload.reviewer_note or "Batch approved by user.",
            )
        )
        db.add(
            ActivityLog(
                user_id=current_user.id,
                action="application_approved_batch",
                details={"application_id": app_obj.id, "content_hash": computed_hash},
            )
        )
        db.commit()
        db.refresh(app_obj)

        try:
            sub = _submission_agent.submit_approved(db, app_obj)
        except SubmissionBlockedError as exc:
            failed_count += 1
            results.append(
                BatchApproveItemResult(
                    application_id=app_obj.id,
                    job_title=job_title,
                    company=company,
                    location=location,
                    source=source,
                    status=app_obj.status,
                    channel="blocked",
                    submitted=False,
                    message=str(exc),
                )
            )
            continue

        if sub.submitted:
            submitted_count += 1
        elif sub.status == ApplicationStatus.MANUAL_ACTION_REQUIRED:
            manual_count += 1
        else:
            failed_count += 1

        results.append(
            BatchApproveItemResult(
                application_id=app_obj.id,
                job_title=job_title,
                company=company,
                location=location,
                source=source,
                status=sub.status,
                channel=sub.channel,
                submitted=sub.submitted,
                submission_reference=sub.submission_reference,
                manual_apply_url=sub.manual_apply_url,
                message=sub.message,
            )
        )

    db.add(
        Notification(
            user_id=current_user.id,
            notification_type="batch_apply_summary",
            message=(
                f"Batch apply complete: {submitted_count} submitted, "
                f"{manual_count} ready for manual apply, {failed_count} failed."
            ),
            metadata_json={
                "submitted_count": submitted_count,
                "manual_action_count": manual_count,
                "failed_count": failed_count,
                "skipped_count": skipped_count,
            },
        )
    )
    db.commit()

    return BatchApproveResponse(
        total_requested=len(targets),
        submitted_count=submitted_count,
        manual_action_count=manual_count,
        failed_count=failed_count,
        skipped_count=skipped_count,
        results=results,
    )


@router.get("/summary", response_model=ApplicationSummaryResponse)
def get_application_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationSummaryResponse:
    """Return exact counts of how many jobs were applied to, pending, manual, interviews, and offers."""
    apps = db.query(Application).filter(Application.user_id == current_user.id).all()
    counts = {s: 0 for s in ApplicationStatus.ALL}
    by_source: dict[str, int] = {}
    by_location: dict[str, int] = {}

    for app_obj in apps:
        counts[app_obj.status] = counts.get(app_obj.status, 0) + 1
        if app_obj.job:
            src = app_obj.job.source or "unknown"
            by_source[src] = by_source.get(src, 0) + 1
            loc = app_obj.job.location or "Unknown"
            by_location[loc] = by_location.get(loc, 0) + 1

    return ApplicationSummaryResponse(
        total_applications=len(apps),
        submitted_count=counts.get(ApplicationStatus.SUBMITTED, 0),
        manual_action_count=counts.get(ApplicationStatus.MANUAL_ACTION_REQUIRED, 0),
        waiting_for_approval_count=counts.get(ApplicationStatus.WAITING_FOR_APPROVAL, 0)
        + counts.get(ApplicationStatus.PREPARED, 0),
        approved_count=counts.get(ApplicationStatus.APPROVED, 0),
        failed_count=counts.get(ApplicationStatus.SUBMISSION_FAILED, 0),
        interview_count=counts.get(ApplicationStatus.INTERVIEW_INVITATION, 0),
        offer_count=counts.get(ApplicationStatus.OFFER_RECEIVED, 0),
        rejected_count=counts.get(ApplicationStatus.REJECTED, 0),
        withdrawn_count=counts.get(ApplicationStatus.WITHDRAWN, 0),
        by_source=by_source,
        by_location=by_location,
    )


@router.post("/autopilot", response_model=AutopilotResponse)
def run_autopilot(
    payload: AutopilotRequest,
    current_user: User = Depends(require_registered_user),
    db: Session = Depends(get_db),
) -> AutopilotResponse:
    """One-click Auto-Pilot: discover -> match -> prepare tailored docs -> optionally submit via authorized APIs.

    SAFETY: Only submits automatically when `auto_apply_approved=True` is explicitly sent by the user,
    and ONLY through authorized API connectors (otherwise honestly queues as `manual_action_required`).
    """
    profile = _profile_agent.serialize_profile(_profile_agent.get_or_create_profile(db, current_user))
    prefs_obj = _profile_agent.get_or_create_preferences(db, current_user.id)
    prefs = {
        "preferred_roles": prefs_obj.preferred_roles,
        "preferred_locations": prefs_obj.preferred_locations,
        "salary_min": prefs_obj.salary_min,
        "salary_max": prefs_obj.salary_max,
        "employment_type": prefs_obj.employment_type,
        "work_mode": prefs_obj.work_mode,
        "notice_period": prefs_obj.notice_period,
        "willing_to_relocate": prefs_obj.willing_to_relocate,
    }

    effective_query = (payload.query or "").strip() or (
        prefs_obj.preferred_roles[0] if prefs_obj.preferred_roles else ""
    )
    effective_loc = (payload.location or "").strip() or (
        prefs_obj.preferred_locations[0] if prefs_obj.preferred_locations else "India"
    )

    saved_extras = get_user_connector_search_extras(db, current_user.id)
    search_req = JobSearchRequest(
        query=effective_query,
        skills=(profile.get("skills") or {}).get("technical", [])[:5],
        location=effective_loc,
        greenhouse_boards=saved_extras["greenhouse_boards"],
        lever_companies=saved_extras["lever_companies"],
        career_feed_urls=saved_extras["career_feed_urls"],
    )
    user_discovery = JobDiscoveryAgent(connectors=get_all_connectors(db=db, user_id=current_user.id))
    jobs, new_added, _dupes, _reports = user_discovery.search_and_store(db, search_req)

    for job in jobs:
        _matching_agent.score_and_save(
            db, user_id=current_user.id, profile=profile, preferences=prefs, job=job
        )

    all_matches = (
        db.query(JobMatch)
        .join(Job, Job.id == JobMatch.job_id)
        .filter(
            JobMatch.user_id == current_user.id,
            Job.is_active.is_(True),
            JobMatch.match_score >= payload.min_score,
        )
        .order_by(JobMatch.match_score.desc())
        .all()
    )
    qualified = [m for m in all_matches if location_matches(effective_loc, m.job.location)][
        : payload.max_applications
    ]

    prepared_count = 0
    submitted_count = 0
    manual_ready_count = 0
    waiting_count = 0
    failed_count = 0
    results: list[BatchApproveItemResult] = []

    for m in qualified:
        app_obj, is_new = _create_prepared_application(db, current_user=current_user, job=m.job)
        if is_new:
            prepared_count += 1

        if app_obj.status == ApplicationStatus.SUBMITTED:
            results.append(
                BatchApproveItemResult(
                    application_id=app_obj.id,
                    job_title=m.job.title,
                    company=m.job.company,
                    location=m.job.location,
                    source=m.job.source,
                    status=app_obj.status,
                    channel=app_obj.submission_channel or "already_submitted",
                    submitted=True,
                    submission_reference=app_obj.submission_reference,
                    manual_apply_url=m.job.apply_url or m.job.job_url,
                    message="Already submitted earlier.",
                )
            )
            continue

        if not payload.auto_apply_approved:
            waiting_count += 1
            results.append(
                BatchApproveItemResult(
                    application_id=app_obj.id,
                    job_title=m.job.title,
                    company=m.job.company,
                    location=m.job.location,
                    source=m.job.source,
                    status=app_obj.status,
                    channel="approval_queue",
                    submitted=False,
                    manual_apply_url=m.job.apply_url or m.job.job_url,
                    message="Prepared and waiting in your Approval Queue.",
                )
            )
            continue

        computed_hash = compute_application_content_hash(
            job_id=app_obj.job_id,
            resume_content=app_obj.tailored_resume_data,
            cover_letter_content=app_obj.cover_letter_text,
            screening_answers=app_obj.screening_answers,
        )
        app_obj.current_content_hash = computed_hash
        app_obj.status = ApplicationStatus.APPROVED
        db.add(
            ApplicationApproval(
                application_id=app_obj.id,
                approved=True,
                approved_at=datetime.now(timezone.utc),
                content_hash=computed_hash,
                invalidated=False,
                reviewer_note="Explicitly authorized via Auto-Pilot run.",
            )
        )
        db.commit()
        db.refresh(app_obj)

        try:
            sub = _submission_agent.submit_approved(db, app_obj)
        except SubmissionBlockedError as exc:
            failed_count += 1
            results.append(
                BatchApproveItemResult(
                    application_id=app_obj.id,
                    job_title=m.job.title,
                    company=m.job.company,
                    location=m.job.location,
                    source=m.job.source,
                    status=app_obj.status,
                    channel="blocked",
                    submitted=False,
                    manual_apply_url=m.job.apply_url or m.job.job_url,
                    message=str(exc),
                )
            )
            continue

        if sub.submitted:
            submitted_count += 1
        elif sub.status == ApplicationStatus.MANUAL_ACTION_REQUIRED:
            manual_ready_count += 1
        else:
            failed_count += 1

        results.append(
            BatchApproveItemResult(
                application_id=app_obj.id,
                job_title=m.job.title,
                company=m.job.company,
                location=m.job.location,
                source=m.job.source,
                status=sub.status,
                channel=sub.channel,
                submitted=sub.submitted,
                submission_reference=sub.submission_reference,
                manual_apply_url=sub.manual_apply_url,
                message=sub.message,
            )
        )

    msg = (
        f"Auto-Pilot complete: discovered {len(jobs)} job(s), matched {len(qualified)} >= {payload.min_score}%, "
        f"prepared {prepared_count}, submitted {submitted_count}, "
        f"{manual_ready_count} ready for quick manual apply, {waiting_count} waiting for approval."
    )
    db.add(
        Notification(
            user_id=current_user.id,
            notification_type="autopilot_summary",
            message=msg,
            metadata_json={
                "submitted_count": submitted_count,
                "manual_ready_count": manual_ready_count,
                "prepared_count": prepared_count,
            },
        )
    )
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="autopilot_completed",
            details={
                "query": effective_query,
                "location": effective_loc,
                "auto_apply_approved": payload.auto_apply_approved,
                "submitted_count": submitted_count,
                "manual_ready_count": manual_ready_count,
            },
        )
    )
    db.commit()

    return AutopilotResponse(
        query=effective_query,
        location=effective_loc,
        min_score=payload.min_score,
        jobs_discovered=len(jobs),
        new_jobs_added=new_added,
        jobs_matched=len(qualified),
        applications_prepared=prepared_count,
        submitted_count=submitted_count,
        manual_ready_count=manual_ready_count,
        waiting_approval_count=waiting_count,
        failed_count=failed_count,
        results=results,
        message=msg,
    )


@router.get("/pending", response_model=list[ApplicationOut])
def list_pending_applications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationOut]:
    apps = (
        db.query(Application)
        .filter(
            Application.user_id == current_user.id,
            Application.status.in_([ApplicationStatus.PREPARED, ApplicationStatus.WAITING_FOR_APPROVAL]),
        )
        .order_by(Application.updated_at.desc())
        .all()
    )
    return [_serialize_application(db, a) for a in apps]


@router.get("/tracking", response_model=list[ApplicationOut])
def get_tracking_list(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationOut]:
    q = db.query(Application).join(Job, Job.id == Application.job_id).filter(Application.user_id == current_user.id)
    if status_filter:
        q = q.filter(Application.status == status_filter.lower().strip())
    if search:
        term = f"%{search.strip()}%"
        q = q.filter((Job.title.ilike(term)) | (Job.company.ilike(term)))
    apps = q.order_by(Application.updated_at.desc()).all()
    return [_serialize_application(db, a) for a in apps]


@router.get("", response_model=list[ApplicationOut])
def list_applications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationOut]:
    apps = (
        db.query(Application)
        .filter(Application.user_id == current_user.id)
        .order_by(Application.updated_at.desc())
        .all()
    )
    return [_serialize_application(db, a) for a in apps]


@router.get("/{application_id}", response_model=ApplicationOut)
def get_application(
    application_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationOut:
    app_obj = _get_owned_application(db, application_id, current_user.id)
    return _serialize_application(db, app_obj)


@router.put("/{application_id}", response_model=ApplicationOut)
def update_application_content(
    application_id: str,
    payload: ApplicationContentUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationOut:
    """Update tailored resume, cover letter, or screening answers.

    CRITICAL INVARIANT: Any content edit after approval automatically invalidates
    all prior approvals and resets status to `waiting_for_approval`.
    """
    app_obj = _get_owned_application(db, application_id, current_user.id)
    if app_obj.status == ApplicationStatus.SUBMITTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot modify an application that has already been submitted.",
        )

    old_hash = app_obj.current_content_hash
    if payload.tailored_resume_data is not None:
        app_obj.tailored_resume_data = payload.tailored_resume_data
    if payload.cover_letter_text is not None:
        app_obj.cover_letter_text = payload.cover_letter_text
    if payload.screening_answers is not None:
        app_obj.screening_answers = payload.screening_answers
    if payload.notes is not None:
        app_obj.notes = payload.notes

    new_hash = compute_application_content_hash(
        job_id=app_obj.job_id,
        resume_content=app_obj.tailored_resume_data,
        cover_letter_content=app_obj.cover_letter_text,
        screening_answers=app_obj.screening_answers,
    )
    app_obj.current_content_hash = new_hash

    if new_hash != old_hash:
        # Invalidate any previous approvals
        db.query(ApplicationApproval).filter(
            ApplicationApproval.application_id == app_obj.id,
            ApplicationApproval.approved.is_(True),
            ApplicationApproval.invalidated.is_(False),
        ).update(
            {
                "invalidated": True,
                "invalidation_reason": "Application documents or answers were modified after approval.",
            }
        )
        if app_obj.status == ApplicationStatus.APPROVED:
            app_obj.status = ApplicationStatus.WAITING_FOR_APPROVAL

        # Regenerate versioned document bundle
        max_ver = (
            db.query(ApplicationDocument)
            .filter(ApplicationDocument.application_id == app_obj.id)
            .order_by(ApplicationDocument.version.desc())
            .first()
        )
        next_ver = (max_ver.version + 1) if max_ver else 1
        res_id, cl_id = _persist_document_bundle(db, app_obj, current_user.id, next_ver, new_hash)
        app_obj.resume_version_id = res_id
        app_obj.cover_letter_id = cl_id

        db.add(
            ActivityLog(
                user_id=current_user.id,
                action="application_content_modified_approval_reset",
                details={"application_id": app_obj.id, "new_version": next_ver},
            )
        )

    db.commit()
    db.refresh(app_obj)
    return _serialize_application(db, app_obj)


class CoverLetterRegenerateRequest(BaseModel):
    tone: str = Field(default="professional", pattern="^(professional|concise|enthusiastic|entry_level|experienced)$")


@router.post("/{application_id}/cover-letter/regenerate", response_model=ApplicationOut)
def regenerate_cover_letter(
    application_id: str,
    payload: CoverLetterRegenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationOut:
    """Regenerate the cover letter in a chosen tone (professional/concise/enthusiastic) and reset approval hash."""
    app_obj = _get_owned_application(db, application_id, current_user.id)
    if app_obj.status == ApplicationStatus.SUBMITTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot modify an application that has already been submitted.",
        )
    profile = _profile_agent.serialize_profile(_profile_agent.get_or_create_profile(db, current_user))
    match = (
        db.query(JobMatch)
        .filter(JobMatch.user_id == current_user.id, JobMatch.job_id == app_obj.job_id)
        .first()
    )
    matched_skills = (match.matching_skills or []) if match else []
    new_letter, mode_c = _cover_letter_agent.generate(
        profile=profile, job=app_obj.job, matched_skills=matched_skills, tone=payload.tone
    )
    app_obj.ai_mode = mode_c
    return update_application_content(
        application_id=application_id,
        payload=ApplicationContentUpdate(cover_letter_text=new_letter),
        current_user=current_user,
        db=db,
    )


@router.post("/{application_id}/approve", response_model=SubmissionResult)
def approve_application(
    application_id: str,
    payload: ApplicationApproveRequest,
    current_user: User = Depends(require_registered_user),
    db: Session = Depends(get_db),
) -> SubmissionResult:
    app_obj = _get_owned_application(db, application_id, current_user.id)
    if app_obj.status == ApplicationStatus.SUBMITTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This application has already been submitted.",
        )

    computed_hash = compute_application_content_hash(
        job_id=app_obj.job_id,
        resume_content=app_obj.tailored_resume_data,
        cover_letter_content=app_obj.cover_letter_text,
        screening_answers=app_obj.screening_answers,
    )
    if payload.expected_content_hash and payload.expected_content_hash != computed_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Application content changed since you loaded it. Please refresh and review again.",
        )

    app_obj.current_content_hash = computed_hash
    app_obj.status = ApplicationStatus.APPROVED

    approval = ApplicationApproval(
        application_id=app_obj.id,
        approved=True,
        approved_at=datetime.now(timezone.utc),
        content_hash=computed_hash,
        invalidated=False,
        reviewer_note=payload.reviewer_note,
    )
    db.add(approval)
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="application_approved",
            details={"application_id": app_obj.id, "content_hash": computed_hash},
        )
    )
    db.commit()
    db.refresh(app_obj)

    if payload.auto_submit:
        return _submission_agent.submit_approved(db, app_obj)

    return SubmissionResult(
        application_id=app_obj.id,
        status=app_obj.status,
        channel="pending",
        submitted=False,
        message="Application approved and saved with content hash lock.",
    )


@router.post("/{application_id}/submit", response_model=SubmissionResult)
def submit_approved_application(
    application_id: str,
    current_user: User = Depends(require_registered_user),
    db: Session = Depends(get_db),
) -> SubmissionResult:
    app_obj = _get_owned_application(db, application_id, current_user.id)
    try:
        return _submission_agent.submit_approved(db, app_obj)
    except SubmissionBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post("/{application_id}/send-email", response_model=SendApplicationEmailResponse)
def send_personal_application_email(
    application_id: str,
    payload: SendApplicationEmailRequest,
    current_user: User = Depends(require_registered_user),
    db: Session = Depends(get_db),
) -> SendApplicationEmailResponse:
    """Send an explicitly approved personal application/follow-up email to a recruiter.

    Attaches tailored PDF resume and cover letter using the user's configured SMTP account.
    """
    if not payload.confirm_send:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation is required: set confirm_send=true after reviewing the email.",
        )

    app_obj = _get_owned_application(db, application_id, current_user.id)
    smtp_cfg = resolve_smtp_config(db=db, user_id=current_user.id)
    if smtp_cfg is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Configure your personal email (Gmail App Password / SMTP) in Settings before sending emails.",
        )

    candidate_name = (app_obj.tailored_resume_data or {}).get("full_name") or current_user.name or "Candidate"
    safe_name = "_".join(str(candidate_name).split()) or "Candidate"
    attachments: list[tuple[str, bytes, str]] = []
    if payload.attach_resume:
        pdf_bytes = generate_resume_pdf(app_obj.tailored_resume_data or {})
        attachments.append((f"{safe_name}_Resume.pdf", pdf_bytes, "application/pdf"))
    if payload.attach_cover_letter and app_obj.cover_letter_text:
        cl_bytes = generate_cover_letter_pdf(app_obj.cover_letter_text, str(candidate_name))
        attachments.append((f"{safe_name}_Cover_Letter.pdf", cl_bytes, "application/pdf"))

    sent, err = send_email_detailed(
        to_email=payload.to_email.strip(),
        subject=payload.subject.strip(),
        body=payload.body.strip(),
        smtp_config=smtp_cfg,
        attachments=attachments,
        reply_to=current_user.email,
    )
    if not sent:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=err or "Failed to send email.")

    computed_hash = compute_application_content_hash(
        job_id=app_obj.job_id,
        resume_content=app_obj.tailored_resume_data,
        cover_letter_content=app_obj.cover_letter_text,
        screening_answers=app_obj.screening_answers,
    )
    app_obj.current_content_hash = computed_hash
    db.add(
        ApplicationApproval(
            application_id=app_obj.id,
            approved=True,
            approved_at=datetime.now(timezone.utc),
            content_hash=computed_hash,
            invalidated=False,
            reviewer_note=f"Approved & sent personally via email to {payload.to_email.strip()}",
        )
    )
    if app_obj.status != ApplicationStatus.SUBMITTED:
        app_obj.status = ApplicationStatus.SUBMITTED
        app_obj.submitted_at = datetime.now(timezone.utc)
    app_obj.submission_channel = "personal_email"
    app_obj.submission_reference = f"email:{payload.to_email.strip()}"
    app_obj.submission_error = None

    job_label = app_obj.job.title if app_obj.job else app_obj.job_id
    company_label = app_obj.job.company if app_obj.job else "Company"
    db.add(
        Notification(
            user_id=current_user.id,
            notification_type="application_submitted",
            message=f"Personal email sent to {payload.to_email.strip()} for {job_label} at {company_label}.",
            metadata_json={"application_id": app_obj.id, "to_email": payload.to_email.strip()},
        )
    )
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="application_sent_personal_email",
            details={
                "application_id": app_obj.id,
                "to_email": payload.to_email.strip(),
                "attachments": [a[0] for a in attachments],
            },
        )
    )
    db.commit()
    return SendApplicationEmailResponse(
        application_id=app_obj.id,
        sent=True,
        to_email=payload.to_email.strip(),
        status=app_obj.status,
        message=f"Email sent successfully to {payload.to_email.strip()} with {len(attachments)} attachment(s).",
    )


@router.post("/{application_id}/reject", response_model=ApplicationOut)
def reject_application(
    application_id: str,
    payload: ApplicationRejectRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationOut:
    app_obj = _get_owned_application(db, application_id, current_user.id)
    app_obj.status = ApplicationStatus.REJECTED
    db.add(
        ApplicationApproval(
            application_id=app_obj.id,
            approved=False,
            approved_at=None,
            content_hash=app_obj.current_content_hash or "",
            invalidated=False,
            reviewer_note=payload.reason,
        )
    )
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="application_rejected_by_user",
            details={"application_id": app_obj.id, "reason": payload.reason},
        )
    )
    db.commit()
    db.refresh(app_obj)
    return _serialize_application(db, app_obj)


@router.put("/{application_id}/status", response_model=ApplicationOut)
def update_application_status(
    application_id: str,
    payload: ApplicationStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationOut:
    app_obj = _get_owned_application(db, application_id, current_user.id)
    try:
        _tracking_agent.update_status(
            db,
            application=app_obj,
            new_status=payload.status,
            notes=payload.notes,
            submission_reference=payload.submission_reference,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _serialize_application(db, app_obj)


@router.get("/{application_id}/documents/{doc_id}/download")
def download_application_document(
    application_id: str,
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    app_obj = _get_owned_application(db, application_id, current_user.id)
    doc_rec = (
        db.query(ApplicationDocument)
        .filter(ApplicationDocument.id == doc_id, ApplicationDocument.application_id == app_obj.id)
        .first()
    )
    if doc_rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    try:
        content = get_storage().read_bytes(doc_rec.file_url)
    except FileNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored file missing.")

    is_pdf = doc_rec.document_type.endswith("_pdf")
    media_type = (
        "application/pdf"
        if is_pdf
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    ext = "pdf" if is_pdf else "docx"
    filename = f"{doc_rec.document_type}_v{doc_rec.version}.{ext}"
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
