"""Resume upload, AI parsing, download, and candidate profile routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.candidate_profile import CandidateProfileAgent
from app.agents.resume_intelligence import ResumeIntelligenceAgent
from app.api.deps import get_current_user
from app.core.access import check_and_record_usage, get_tier_limits, is_guest_user
from app.core.database import get_db
from app.core.storage import get_storage
from app.models.activity import ActivityLog
from app.models.resume import Resume
from app.models.user import User
from app.schemas.resume import CandidateProfileOut, CandidateProfileUpdate, ResumeOut
from app.services.document_generator import (
    RESUME_TEMPLATES,
    TEMPLATE_IDS,
    generate_resume_docx,
    generate_resume_pdf,
)
from app.services.document_parser import DocumentValidationError, extract_resume_text
from app.services.resume_analyzer import analyze_resume_ats

router = APIRouter(prefix="/resume", tags=["Resume & Profile"])
_resume_agent = ResumeIntelligenceAgent()
_profile_agent = CandidateProfileAgent()


@router.post("/upload", response_model=ResumeOut, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Resume:
    data = await file.read()
    filename = file.filename or "resume.pdf"
    content_type = file.content_type or "application/octet-stream"

    try:
        ext, raw_text = extract_resume_text(filename, content_type, data)
    except DocumentValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    storage_ref = get_storage().save_bytes(
        user_id=current_user.id,
        category="resumes",
        filename=filename,
        content=data,
        content_type=content_type,
    )

    parsed_data, ai_mode = _resume_agent.parse(raw_text)

    # Guest users hold 1 active resume at a time — replace previous guest file automatically
    existing_resumes = (
        db.query(Resume)
        .filter(Resume.user_id == current_user.id)
        .order_by(Resume.created_at.desc())
        .all()
    )
    max_resumes = get_tier_limits(is_guest_user(current_user))["max_resumes"]
    if is_guest_user(current_user) and len(existing_resumes) >= max_resumes:
        for old in existing_resumes:
            get_storage().delete(old.original_file_url)
            db.delete(old)
        db.flush()
    elif not is_guest_user(current_user) and len(existing_resumes) >= max_resumes:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Maximum of {max_resumes} stored resumes reached. Please delete an older resume first.",
        )

    # Mark previous primary resumes as non-primary while preserving originals
    db.query(Resume).filter(Resume.user_id == current_user.id, Resume.is_primary.is_(True)).update(
        {"is_primary": False}
    )

    resume = Resume(
        user_id=current_user.id,
        filename=filename,
        content_type="application/pdf" if ext == ".pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        file_size_bytes=len(data),
        original_file_url=storage_ref,
        raw_text=raw_text,
        parsed_content=parsed_data.model_dump(),
        ai_mode=ai_mode,
        is_primary=True,
    )
    db.add(resume)
    db.flush()

    _profile_agent.apply_parsed_resume(db, current_user, parsed_data)

    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="resume_uploaded",
            details={"resume_id": resume.id, "filename": filename, "ai_mode": ai_mode},
        )
    )
    db.commit()
    db.refresh(resume)
    return resume


@router.get("/list", response_model=list[ResumeOut])
def list_resumes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Resume]:
    return (
        db.query(Resume)
        .filter(Resume.user_id == current_user.id)
        .order_by(Resume.created_at.desc())
        .all()
    )


class ResumeBuildRequest(BaseModel):
    template: str = Field(default="modern_indigo", max_length=40)
    format: str = Field(default="pdf", pattern="^(pdf|docx)$")
    resume_data: dict


@router.get("/templates")
def list_resume_templates() -> dict:
    """Return available Resume Maker templates (public catalog)."""
    return {"templates": RESUME_TEMPLATES}


@router.post("/build")
def build_resume_document(
    payload: ResumeBuildRequest,
    current_user: User = Depends(get_current_user),
) -> Response:
    """Generate a downloadable PDF or DOCX resume using the chosen template."""
    tpl = payload.template if payload.template in TEMPLATE_IDS else "modern_indigo"
    raw_name = str(payload.resume_data.get("full_name") or current_user.name or "Resume")
    safe_name = "_".join(raw_name.split())[:60] or "Resume"
    if payload.format == "docx":
        content = generate_resume_docx(payload.resume_data, template=tpl)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}_{tpl}.docx"'},
        )
    content = generate_resume_pdf(payload.resume_data, template=tpl)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_{tpl}.pdf"'},
    )


class ResumeAnalyzeRequest(BaseModel):
    template: str = Field(default="modern_indigo", max_length=40)
    resume_data: dict
    target_job_title: str = Field(default="", max_length=150)
    job_description: str = Field(default="", max_length=15000)


@router.post("/analyze")
def analyze_resume_for_ats(
    payload: ResumeAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Compute ATS readiness score (0-100), suited job titles, and target JD keyword match (rate-limited by tier)."""
    check_and_record_usage(
        db,
        current_user,
        action="usage_resume_analysis",
        limit_key="resume_analyses_per_day",
        friendly_name="resume analyses",
    )
    return analyze_resume_ats(
        resume_data=payload.resume_data,
        template=payload.template,
        target_job_title=payload.target_job_title,
        job_description=payload.job_description,
    )


@router.get("/{resume_id}/download")
def download_original_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    resume = (
        db.query(Resume)
        .filter(Resume.id == resume_id, Resume.user_id == current_user.id)
        .first()
    )
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    try:
        content = get_storage().read_bytes(resume.original_file_url)
    except FileNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume file not found in storage.")
    return Response(
        content=content,
        media_type=resume.content_type,
        headers={"Content-Disposition": f'attachment; filename="{resume.filename}"'},
    )


@router.delete("/{resume_id}")
def delete_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Permanently delete a stored resume belonging to the authenticated user."""
    resume = (
        db.query(Resume)
        .filter(Resume.id == resume_id, Resume.user_id == current_user.id)
        .first()
    )
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    was_primary = resume.is_primary
    filename = resume.filename
    get_storage().delete(resume.original_file_url)
    db.delete(resume)
    db.flush()

    # Promote newest remaining resume if the deleted one was primary
    if was_primary:
        replacement = (
            db.query(Resume)
            .filter(Resume.user_id == current_user.id)
            .order_by(Resume.created_at.desc())
            .first()
        )
        if replacement is not None:
            replacement.is_primary = True

    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="resume_deleted",
            details={"resume_id": resume_id, "filename": filename},
        )
    )
    db.commit()
    return {"message": f"Deleted resume '{filename}'."}


@router.get("/profile", response_model=CandidateProfileOut)
def get_candidate_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    profile = _profile_agent.get_or_create_profile(db, current_user)
    return _profile_agent.serialize_profile(profile)


@router.put("/profile", response_model=CandidateProfileOut)
def update_candidate_profile(
    payload: CandidateProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    profile = _profile_agent.update_profile(db, current_user, payload)
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="profile_updated",
            details={"fields": list(payload.model_dump(exclude_unset=True).keys())},
        )
    )
    db.commit()
    return _profile_agent.serialize_profile(profile)
