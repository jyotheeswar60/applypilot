"""Job discovery, matching, listing, and manual import routes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.candidate_profile import CandidateProfileAgent
from app.agents.job_discovery import JobDiscoveryAgent, extract_skills_from_description
from app.agents.job_matching import JobMatchingAgent
from app.api.deps import get_current_user
from app.core.access import get_tier_limits, is_guest_user
from app.connectors.base import location_matches
from app.connectors.registry import get_all_connectors, get_user_connector_search_extras
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import compute_job_fingerprint
from app.models.activity import ActivityLog, Notification
from app.models.job import Job, JobMatch
from app.models.user import User, UserSettings
from app.schemas.job import JobMatchOut, JobOut, JobSearchRequest, JobSearchResponse
from app.services.email_service import send_email_notification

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

    effective_limit = min(limit, get_tier_limits(is_guest_user(current_user))["job_matches_per_search"])
    matches = q.order_by(JobMatch.match_score.desc()).limit(effective_limit).all()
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


class WalkInDriveCreate(BaseModel):
    """Add/track a walk-in interview drive discovered on any company portal or job board."""

    title: str = Field(..., min_length=2, max_length=255)
    company: str = Field(..., min_length=1, max_length=255)
    location: str = Field(..., min_length=2, max_length=255)
    venue: str = Field(default="", max_length=500)
    walkin_date: str = Field(default="", max_length=60)  # YYYY-MM-DD or readable date
    walkin_time: str = Field(default="", max_length=80)  # e.g. "9:30 AM - 2:00 PM"
    description: str = Field(default="", max_length=10000)
    source: str = Field(default="walk_in_board", max_length=60)
    job_url: str = Field(..., min_length=8, max_length=1000)
    salary: Optional[str] = Field(default=None, max_length=120)
    experience: Optional[str] = Field(default=None, max_length=120)


_WALKIN_KEYWORDS = (
    "walk-in",
    "walk in",
    "walkin",
    "hiring drive",
    "open drive",
    "recruitment drive",
    "mega drive",
    "in-person interview",
    "off-campus drive",
    "direct interview",
)


def _is_walkin_job(job: Job) -> bool:
    meta = job.raw_metadata or {}
    if meta.get("is_walkin"):
        return True
    blob = f"{job.title} {job.description}".lower()
    return any(kw in blob for kw in _WALKIN_KEYWORDS)


def _walkin_discovery_links(location: str, query: str = "") -> list[dict]:
    loc_clean = (location or "India").strip()
    role_clean = (query or "").strip()
    slug_loc = "-".join(loc_clean.lower().split())
    q_loc = quote_plus(loc_clean)
    naukri_url = (
        f"https://www.naukri.com/walkin-jobs-in-{slug_loc}?k={quote_plus(role_clean)}&jobAge=30"
        if role_clean
        else f"https://www.naukri.com/walkin-jobs-in-{slug_loc}?jobAge=30"
    )
    kw_text = f"{role_clean} walk in".strip() if role_clean else "walk in"
    li_kw = f"{role_clean} walk-in".strip() if role_clean else "walk-in"
    role_note = f" for '{role_clean}'" if role_clean else ""
    return [
        {
            "platform": "Naukri Walk-In Drives",
            "url": naukri_url,
            "note": f"Filtered{role_note} in {loc_clean} (last 30 days) on Naukri.",
        },
        {
            "platform": "Indeed Walk-In Jobs",
            "url": f"https://in.indeed.com/jobs?q={quote_plus(kw_text)}&l={q_loc}&fromage=30",
            "note": f"Filtered{role_note} in {loc_clean} (last 30 days) on Indeed India.",
        },
        {
            "platform": "LinkedIn Walk-In Posts",
            "url": f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(li_kw)}&location={q_loc}&f_TPR=r2592000",
            "note": f"Filtered{role_note} in {loc_clean} (past month) on LinkedIn.",
        },
        {
            "platform": "Freshersworld Walk-Ins",
            "url": f"https://www.freshersworld.com/jobs/jobsearch/walkin-jobs-in-{slug_loc}",
            "note": f"Freshers & experienced walk-in drives in {loc_clean}.",
        },
    ]


@router.get("/walk-ins")
def list_walkin_jobs(
    location: str = Query(default="India", max_length=150),
    query: str = Query(default="", max_length=120),
    days: int = Query(default=30, ge=1, le=90),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """List all discovered & saved walk-in interview drives matching job title and location for the past month."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    role_filter = query.strip().lower()
    jobs = db.query(Job).filter(Job.is_active.is_(True)).order_by(Job.created_at.desc()).all()

    matched_walkins: list[dict] = []
    for job in jobs:
        if not _is_walkin_job(job):
            continue
        if not location_matches(location, job.location):
            continue
        if role_filter:
            haystack = f"{job.title} {job.company} {job.description}".lower()
            if role_filter not in haystack:
                continue
        ref_dt = job.posted_at or job.created_at
        if ref_dt is not None:
            if ref_dt.tzinfo is None:
                ref_dt = ref_dt.replace(tzinfo=timezone.utc)
            if ref_dt < cutoff:
                continue

        match = (
            db.query(JobMatch)
            .filter(JobMatch.user_id == current_user.id, JobMatch.job_id == job.id)
            .first()
        )
        meta = job.raw_metadata or {}
        matched_walkins.append(
            {
                "id": job.id,
                "title": job.title,
                "company": job.company,
                "location": job.location,
                "description": job.description,
                "salary": job.salary,
                "experience": job.experience,
                "employment_type": job.employment_type,
                "work_mode": job.work_mode,
                "required_skills": job.required_skills or [],
                "source": job.source,
                "job_url": job.job_url,
                "venue": meta.get("venue") or "",
                "walkin_date": meta.get("walkin_date") or "",
                "walkin_time": meta.get("walkin_time") or "",
                "posted_at": job.posted_at.isoformat() if job.posted_at else job.created_at.isoformat(),
                "match_score": match.match_score if match else None,
                "matching_skills": match.matching_skills if match else [],
                "missing_skills": match.missing_skills if match else [],
            }
        )

    return {
        "location": location,
        "query": query.strip(),
        "days": days,
        "total_walkins": len(matched_walkins),
        "walk_ins": matched_walkins,
        "platform_links": _walkin_discovery_links(location, query=query),
        "note": (
            "Includes all walk-in drives found across your connected company platforms/feeds "
            "plus any walk-ins you added manually. Use the platform links for live Naukri, Indeed, "
            "LinkedIn, and Freshersworld listings filtered to the past 30 days."
        ),
    }


@router.post("/walk-ins/add", status_code=status.HTTP_201_CREATED)
def add_walkin_drive(
    payload: WalkInDriveCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Save a walk-in drive with venue, date, and timing, and score it against your profile."""
    if not payload.job_url.lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="job_url must start with http:// or https://")

    desc = payload.description.strip() or f"Walk-in drive for {payload.title} at {payload.company}."
    if "walk" not in desc.lower():
        desc = f"Walk-in interview drive. {desc}"

    fingerprint = compute_job_fingerprint(payload.title, payload.company, payload.location, payload.job_url)
    job = db.query(Job).filter(Job.fingerprint == fingerprint).first()
    meta = {
        "is_walkin": True,
        "venue": payload.venue.strip(),
        "walkin_date": payload.walkin_date.strip(),
        "walkin_time": payload.walkin_time.strip(),
    }
    if job is None:
        job = Job(
            fingerprint=fingerprint,
            title=payload.title.strip(),
            company=payload.company.strip(),
            location=payload.location.strip(),
            description=desc,
            salary=payload.salary,
            experience=payload.experience,
            employment_type="walk-in",
            work_mode="onsite",
            required_skills=extract_skills_from_description(f"{payload.title} {desc}"),
            source=payload.source.lower().strip(),
            job_url=payload.job_url.strip(),
            apply_url=payload.job_url.strip(),
            supports_api_apply=False,
            is_active=True,
            raw_metadata=meta,
            posted_at=datetime.now(timezone.utc),
        )
        db.add(job)
        db.commit()
        db.refresh(job)
    else:
        job.raw_metadata = {**(job.raw_metadata or {}), **meta}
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
    return {
        "id": job.id,
        "title": job.title,
        "company": job.company,
        "location": job.location,
        "venue": meta["venue"],
        "walkin_date": meta["walkin_date"],
        "walkin_time": meta["walkin_time"],
        "job_url": job.job_url,
        "match_score": match.match_score,
    }


def _run_daily_check_for_user(db: Session, user: User) -> dict:
    profile = _profile_agent.serialize_profile(_profile_agent.get_or_create_profile(db, user))
    prefs_obj = _profile_agent.get_or_create_preferences(db, user.id)
    prefs = {
        "preferred_roles": prefs_obj.preferred_roles,
        "preferred_locations": prefs_obj.preferred_locations,
        "salary_min": prefs_obj.salary_min,
        "salary_max": prefs_obj.salary_max,
        "employment_type": prefs_obj.employment_type,
        "work_mode": prefs_obj.work_mode,
        "willing_to_relocate": prefs_obj.willing_to_relocate,
    }
    user_settings = db.query(UserSettings).filter(UserSettings.user_id == user.id).first()
    min_score = user_settings.minimum_match_score if user_settings else 65
    query = prefs_obj.preferred_roles[0] if prefs_obj.preferred_roles else ""
    location = prefs_obj.preferred_locations[0] if prefs_obj.preferred_locations else "India"

    saved_extras = get_user_connector_search_extras(db, user.id)
    req = JobSearchRequest(
        query=query,
        skills=(profile.get("skills") or {}).get("technical", [])[:5],
        location=location,
        sources=user_settings.enabled_sources if user_settings else [],
        greenhouse_boards=saved_extras["greenhouse_boards"],
        lever_companies=saved_extras["lever_companies"],
        career_feed_urls=saved_extras["career_feed_urls"],
    )
    user_discovery = JobDiscoveryAgent(connectors=get_all_connectors(db=db, user_id=user.id))
    jobs, new_added, dupes, _reports = user_discovery.search_and_store(db, req)

    strong_matches = 0
    walkins_found = 0
    for job in jobs:
        if _is_walkin_job(job):
            walkins_found += 1
        match = _matching_agent.score_and_save(
            db, user_id=user.id, profile=profile, preferences=prefs, job=job
        )
        if match.match_score >= min_score:
            strong_matches += 1

    summary_msg = (
        f"Daily check complete ({location}): {new_added} new job(s), "
        f"{strong_matches} strong match(es) (>= {min_score}%), {walkins_found} walk-in drive(s)."
    )
    db.add(
        Notification(
            user_id=user.id,
            notification_type="daily_check",
            message=summary_msg,
            metadata_json={
                "new_jobs": new_added,
                "strong_matches": strong_matches,
                "walkins_found": walkins_found,
            },
        )
    )
    db.add(
        ActivityLog(
            user_id=user.id,
            action="daily_check_completed",
            details={"new_jobs": new_added, "strong_matches": strong_matches, "walkins": walkins_found},
        )
    )
    db.commit()

    if (new_added > 0 or walkins_found > 0) and (user_settings is None or user_settings.email_notifications_enabled):
        send_email_notification(
            to_email=user.email,
            subject="ApplyPilot Daily Job & Walk-In Digest",
            body=summary_msg,
            db=db,
            user_id=user.id,
        )

    return {
        "user_id": user.id,
        "location": location,
        "jobs_checked": len(jobs),
        "new_jobs_added": new_added,
        "duplicates_skipped": dupes,
        "strong_matches": strong_matches,
        "walkins_found": walkins_found,
        "message": summary_msg,
    }


@router.post("/daily-check")
def run_daily_check_current_user(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Run an immediate daily check across all connected company platforms for the logged-in user."""
    return _run_daily_check_for_user(db, current_user)


@router.post("/daily-check-all")
def run_daily_check_all_users(
    x_cron_secret: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Protected cron endpoint for GitHub Actions daily schedule (requires X-Cron-Secret)."""
    expected = get_settings().cron_secret.strip()
    if not expected or x_cron_secret != expected:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or missing cron secret.")

    users = db.query(User).filter(User.is_active.is_(True)).all()
    results = [_run_daily_check_for_user(db, u) for u in users]
    return {"users_checked": len(results), "results": results}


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
