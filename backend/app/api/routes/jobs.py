"""Job discovery, matching, listing, and manual import routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.candidate_profile import CandidateProfileAgent
from app.agents.job_discovery import JobDiscoveryAgent, extract_skills_from_description
from app.agents.job_matching import JobMatchingAgent
from app.api.deps import get_current_user
from app.connectors.base import location_matches
from app.connectors.registry import get_all_connectors, get_user_connector_search_extras
from app.core.database import get_db
from app.core.security import compute_job_fingerprint
from app.models.activity import ActivityLog, Notification
from app.models.job import Job, JobMatch
from app.models.user import User, UserSettings
from app.schemas.job import JobMatchOut, JobOut, JobSearchRequest, JobSearchResponse

router = APIRouter(prefix="/jobs", tags=["Jobs & Matching"])
_discovery_agent = JobDiscoveryAgent()
_matching_agent = JobMatchingAgent()
_profile_agent = CandidateProfileAgent()


class ManualJobImport(BaseModel):
    """Allows users to import a posting discovered manually on LinkedIn/Naukri/Indeed/Wellfound/Internshala."""

    title: str = Field(..., min_length=2, max_length=255)
    company: str = Field(..., min_length=1, max_length=255)
    location: str = Field(default="India", max_length=255)
    description: str = Field(..., min_length=10, max_length=25000)
    source: str = Field(default="linkedin", max_length=60)
    job_url: str = Field(..., min_length=8, max_length=1000)
    salary: Optional[str] = Field(default=None, max_length=120)
    salary_min: Optional[int] = Field(default=None, ge=0)
    salary_max: Optional[int] = Field(default=None, ge=0)
    experience: Optional[str] = Field(default=None, max_length=120)
    employment_type: Optional[str] = Field(default=None, max_length=60)
    work_mode: Optional[str] = Field(default=None, max_length=40)


@router.post("/search", response_model=JobSearchResponse)
def search_jobs(
    payload: JobSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobSearchResponse:
    # Merge user's saved connector boards/companies/feeds with request values
    saved_extras = get_user_connector_search_extras(db, current_user.id)
    merged_request = payload.model_copy(
        update={
            "greenhouse_boards": list(
                dict.fromkeys([*payload.greenhouse_boards, *saved_extras["greenhouse_boards"]])
            ),
            "lever_companies": list(
                dict.fromkeys([*payload.lever_companies, *saved_extras["lever_companies"]])
            ),
            "career_feed_urls": list(
                dict.fromkeys([*payload.career_feed_urls, *saved_extras["career_feed_urls"]])
            ),
        }
    )
    user_connectors = get_all_connectors(db=db, user_id=current_user.id)
    user_discovery = JobDiscoveryAgent(connectors=user_connectors)
    jobs, new_added, duplicates, reports = user_discovery.search_and_store(db, merged_request)

    profile = _profile_agent.serialize_profile(_profile_agent.get_or_create_profile(db, current_user))
    prefs_obj = _profile_agent.get_or_create_preferences(db, current_user.id)
    prefs = {
        "preferred_roles": prefs_obj.preferred_roles,
        "preferred_locations": prefs_obj.preferred_locations,
        "salary_min": prefs_obj.salary_min,
        "salary_max": prefs_obj.salary_max,
        "employment_type": prefs_obj.employment_type,
        "work_mode": prefs_obj.work_mode,
        "willing_to_relocate": prefs_obj.willing_to_relocate,
    }
    user_settings = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    min_score = user_settings.minimum_match_score if user_settings else 65

    strong_matches = 0
    for job in jobs:
        match = _matching_agent.score_and_save(
            db, user_id=current_user.id, profile=profile, preferences=prefs, job=job
        )
        if match.match_score >= min_score:
            strong_matches += 1

    if strong_matches > 0:
        db.add(
            Notification(
                user_id=current_user.id,
                notification_type="new_matches",
                message=f"Found {strong_matches} job match(es) meeting your minimum score ({min_score}%).",
                metadata_json={"strong_matches": strong_matches, "query": payload.query},
            )
        )
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action="job_search_completed",
            details={"query": payload.query, "new_jobs": new_added, "matches": len(jobs)},
        )
    )
    db.commit()

    return JobSearchResponse(
        total_found=len(jobs),
        new_jobs_added=new_added,
        duplicates_skipped=duplicates,
        matches_computed=len(jobs),
        source_reports=reports,
        jobs=[JobOut.model_validate(j) for j in jobs],
    )


@router.post("/import", response_model=JobMatchOut, status_code=status.HTTP_201_CREATED)
def import_manual_job(
    payload: ManualJobImport,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobMatchOut:
    if not payload.job_url.lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="job_url must start with http:// or https://")

    fingerprint = compute_job_fingerprint(payload.title, payload.company, payload.location, payload.job_url)
    job = db.query(Job).filter(Job.fingerprint == fingerprint).first()
    if job is None:
        job = Job(
            fingerprint=fingerprint,
            title=payload.title,
            company=payload.company,
            location=payload.location,
            description=payload.description,
            salary=payload.salary,
            salary_min=payload.salary_min,
            salary_max=payload.salary_max,
            experience=payload.experience,
            employment_type=payload.employment_type,
            work_mode=payload.work_mode,
            required_skills=extract_skills_from_description(f"{payload.title} {payload.description}"),
            source=payload.source.lower().strip(),
            job_url=payload.job_url,
            apply_url=payload.job_url,
            supports_api_apply=False,
            is_active=True,
        )
        db.add(job)
        db.commit()
        db.refresh(job)

    profile = _profile_agent.serialize_profile(_profile_agent.get_or_create_profile(db, current_user))
    prefs_obj = _profile_agent.get_or_create_preferences(db, current_user.id)
    prefs = {
        "preferred_roles": prefs_obj.preferred_roles,
        "preferred_locations": prefs_obj.preferred_locations,
        "salary_min": prefs_obj.salary_min,
        "salary_max": prefs_obj.salary_max,
        "employment_type": prefs_obj.employment_type,
        "work_mode": prefs_obj.work_mode,
        "willing_to_relocate": prefs_obj.willing_to_relocate,
    }
    match = _matching_agent.score_and_save(
        db, user_id=current_user.id, profile=profile, preferences=prefs, job=job
    )
    db.refresh(match)
    return JobMatchOut.model_validate(match)


@router.get("/matches", response_model=list[JobMatchOut])
def get_job_matches(
    min_score: int = Query(default=0, ge=0, le=100),
    location: Optional[str] = None,
    work_mode: Optional[str] = None,
    employment_type: Optional[str] = None,
    skill: Optional[str] = None,
    query: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobMatchOut]:
    q = (
        db.query(JobMatch)
        .join(Job, Job.id == JobMatch.job_id)
        .filter(JobMatch.user_id == current_user.id, JobMatch.match_score >= min_score)
    )
    if work_mode:
        q = q.filter(Job.work_mode.ilike(f"%{work_mode.strip()}%"))
    if employment_type:
        q = q.filter(Job.employment_type.ilike(f"%{employment_type.strip()}%"))
    if query:
        term = f"%{query.strip()}%"
        q = q.filter((Job.title.ilike(term)) | (Job.company.ilike(term)) | (Job.description.ilike(term)))

    matches = q.order_by(JobMatch.match_score.desc()).limit(limit).all()
    if location:
        matches = [m for m in matches if location_matches(location, m.job.location)]
    if skill:
        sk = skill.lower().strip()
        matches = [
            m for m in matches
            if any(sk in s.lower() for s in (m.job.required_skills or []))
            or any(sk in s.lower() for s in (m.matching_skills or []))
        ]
    return [JobMatchOut.model_validate(m) for m in matches]


@router.get("/skill-gaps")
def get_skill_gaps(
    limit: int = Query(default=10, ge=1, le=30),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Aggregate the most frequently missing skills across the user's matched jobs."""
    matches = db.query(JobMatch).filter(JobMatch.user_id == current_user.id).all()
    counts: dict[str, int] = {}
    for m in matches:
        for skill in m.missing_skills or []:
            key = skill.strip()
            if key:
                counts[key] = counts.get(key, 0) + 1

    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))[:limit]
    total_jobs = len(matches)
    return {
        "total_jobs_analyzed": total_jobs,
        "top_missing_skills": [
            {
                "skill": name,
                "count": cnt,
                "percentage": round((cnt / total_jobs) * 100) if total_jobs else 0,
            }
            for name, cnt in ranked
        ],
    }


@router.get("", response_model=list[JobOut])
def list_jobs(
    location: Optional[str] = None,
    query: Optional[str] = None,
    source: Optional[str] = None,
    work_mode: Optional[str] = None,
    employment_type: Optional[str] = None,
    salary_min: Optional[int] = Query(default=None, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobOut]:
    q = db.query(Job).filter(Job.is_active.is_(True))
    if location:
        q = q.filter(Job.location.ilike(f"%{location.strip()}%"))
    if source:
        q = q.filter(Job.source == source.lower().strip())
    if work_mode:
        q = q.filter(Job.work_mode.ilike(f"%{work_mode.strip()}%"))
    if employment_type:
        q = q.filter(Job.employment_type.ilike(f"%{employment_type.strip()}%"))
    if salary_min is not None:
        q = q.filter((Job.salary_max >= salary_min) | (Job.salary_min >= salary_min))
    if query:
        term = f"%{query.strip()}%"
        q = q.filter((Job.title.ilike(term)) | (Job.company.ilike(term)) | (Job.description.ilike(term)))
    jobs = q.order_by(Job.created_at.desc()).limit(limit).all()
    return [JobOut.model_validate(j) for j in jobs]


@router.get("/{job_id}", response_model=JobOut)
def get_job(
    job_id: str,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobOut:
    job = db.query(Job).filter(Job.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return JobOut.model_validate(job)
