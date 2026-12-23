"""Resume upload, AI parsing, download, and candidate profile routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.agents.candidate_profile import CandidateProfileAgent
from app.agents.resume_intelligence import ResumeIntelligenceAgent
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.storage import get_storage
from app.models.activity import ActivityLog
from app.models.resume import Resume
from app.models.user import User
from app.schemas.resume import CandidateProfileOut, CandidateProfileUpdate, ResumeOut
from app.services.document_parser import DocumentValidationError, extract_resume_text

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
