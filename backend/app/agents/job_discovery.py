"""Agent 3: Job Discovery Agent.

Coordinates permitted connectors, deduplicates jobs via normalized SHA-256 fingerprints,
extracts baseline skill tags from descriptions, and tracks per-source status reports.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.agents.resume_intelligence import _KNOWN_TECH_SKILLS
from app.connectors.base import ConnectorSearchParams, DiscoveredJob
from app.connectors.registry import get_all_connectors
from app.core.security import compute_job_fingerprint
from app.models.job import Job
from app.schemas.job import JobSearchRequest, SourceStatusReport


def extract_skills_from_description(text: str) -> list[str]:
    if not text:
        return []
    found = [
        skill for skill in _KNOWN_TECH_SKILLS
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])", text, re.IGNORECASE)
    ]
    return list(dict.fromkeys(found))


class JobDiscoveryAgent:
    """Agent 3: Discovers, deduplicates, and persists jobs from authorized sources."""

    def __init__(self, connectors: dict | None = None) -> None:
        self.connectors = connectors if connectors is not None else get_all_connectors()

    def search_and_store(
        self,
        db: Session,
        request: JobSearchRequest,
    ) -> tuple[list[Job], int, int, list[SourceStatusReport]]:
        """Run discovery across requested connectors.

        Returns (persisted_jobs, new_count, duplicates_skipped, source_reports).
        """
        selected_sources = (
            [s.lower().strip() for s in request.sources if s.strip()]
            if request.sources
            else list(self.connectors.keys())
        )
        params = ConnectorSearchParams(
            query=request.query,
            skills=request.skills,
            location=request.location,
            experience_level=request.experience_level,
            salary_min=request.salary_min,
            salary_max=request.salary_max,
            employment_type=request.employment_type,
            work_mode=request.work_mode,
            posted_within_days=request.posted_within_days,
            extra={
                "greenhouse_boards": request.greenhouse_boards,
                "lever_companies": request.lever_companies,
                "career_feed_urls": request.career_feed_urls,
            },
        )

        reports: list[SourceStatusReport] = []
        persisted_jobs: list[Job] = []
        new_count = 0
        duplicates = 0
        cutoff_dt = (
            datetime.now(timezone.utc) - timedelta(days=request.posted_within_days)
            if request.posted_within_days
            else None
        )

        for source_name in selected_sources:
            connector = self.connectors.get(source_name)
            if connector is None:
                reports.append(
                    SourceStatusReport(
                        source=source_name,
                        status="error",
                        message=f"Unknown connector '{source_name}'.",
                    )
                )
                continue

            result = connector.search_jobs(params)
            added_for_source = 0
            dupes_for_source = 0

            for raw_job in result.jobs:
                if cutoff_dt and raw_job.posted_at:
                    posted = raw_job.posted_at
                    if posted.tzinfo is None:
                        posted = posted.replace(tzinfo=timezone.utc)
                    if posted < cutoff_dt:
                        continue

                job_obj, is_new = self._upsert_job(db, raw_job)
                persisted_jobs.append(job_obj)
                if is_new:
                    added_for_source += 1
                    new_count += 1
                else:
                    dupes_for_source += 1
                    duplicates += 1

            reports.append(
                SourceStatusReport(
                    source=result.source,
                    status=result.status,
                    jobs_found=len(result.jobs),
                    jobs_added=added_for_source,
                    duplicates_skipped=dupes_for_source,
                    message=result.message,
                    discovery_url=result.discovery_url,
                )
            )

        db.commit()
        for job in persisted_jobs:
            db.refresh(job)

        # Deduplicate return list preserving order
        seen_ids: set[str] = set()
        unique_jobs: list[Job] = []
        for job in persisted_jobs:
            if job.id not in seen_ids:
                seen_ids.add(job.id)
                unique_jobs.append(job)

        return unique_jobs, new_count, duplicates, reports

    def _upsert_job(self, db: Session, raw: DiscoveredJob) -> tuple[Job, bool]:
        fingerprint = compute_job_fingerprint(raw.title, raw.company, raw.location, raw.job_url)
        existing = db.query(Job).filter(Job.fingerprint == fingerprint).first()
        if existing is not None:
            return existing, False

        skills = raw.required_skills or extract_skills_from_description(f"{raw.title} {raw.description}")
        job = Job(
            fingerprint=fingerprint,
            external_id=raw.external_id,
            title=raw.title[:255],
            company=raw.company[:255],
            location=(raw.location or "India")[:255],
            description=raw.description or "",
            salary=raw.salary,
            salary_min=raw.salary_min,
            salary_max=raw.salary_max,
            experience=raw.experience,
            employment_type=raw.employment_type,
            work_mode=raw.work_mode,
            required_skills=skills,
            source=raw.source,
            job_url=raw.job_url[:1000],
            apply_url=(raw.apply_url or raw.job_url)[:1000],
            supports_api_apply=raw.supports_api_apply,
            is_active=True,
            raw_metadata=raw.raw_metadata,
            posted_at=raw.posted_at,
        )
        db.add(job)
        db.flush()
        return job, True

    def check_and_mark_expired(self, db: Session, job: Job) -> bool:
        """Check availability with the source connector and update `is_active`."""
        connector = self.connectors.get(job.source)
        if connector is None:
            return job.is_active
        is_active = connector.check_job_active(job.job_url, job.external_id)
        if job.is_active != is_active:
            job.is_active = is_active
            db.commit()
            db.refresh(job)
        return is_active
