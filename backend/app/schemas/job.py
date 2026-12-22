"""Job discovery and matching schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class JobSearchRequest(BaseModel):
    query: str = Field(default="", max_length=200)
    skills: list[str] = Field(default_factory=list)
    location: str = Field(default="India", max_length=150)
    experience_level: Optional[str] = Field(default=None, max_length=60)
    salary_min: Optional[int] = Field(default=None, ge=0)
    salary_max: Optional[int] = Field(default=None, ge=0)
    employment_type: Optional[str] = Field(default=None, max_length=60)
    work_mode: Optional[str] = Field(default=None, max_length=40)
    posted_within_days: Optional[int] = Field(default=None, ge=1, le=365)
    sources: list[str] = Field(default_factory=list)
    greenhouse_boards: list[str] = Field(default_factory=list)
    lever_companies: list[str] = Field(default_factory=list)
    career_feed_urls: list[str] = Field(default_factory=list)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    company: str
    location: str
    description: str
    salary: Optional[str] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    experience: Optional[str] = None
    employment_type: Optional[str] = None
    work_mode: Optional[str] = None
    required_skills: list[str] = Field(default_factory=list)
    source: str
    job_url: str
    apply_url: Optional[str] = None
    supports_api_apply: bool
    is_active: bool
    posted_at: Optional[datetime] = None
    created_at: datetime


class JobMatchResult(BaseModel):
    """Structured output contract matching Section 5 Agent 4."""

    match_score: int = Field(..., ge=0, le=100)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    experience_match: bool
    location_match: bool
    recommendation: str
    reason: str
    component_scores: dict[str, float] = Field(default_factory=dict)


class JobMatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    job_id: str
    match_score: int
    component_scores: dict[str, Any] = Field(default_factory=dict)
    matching_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    experience_match: bool
    location_match: bool
    recommendation: str
    explanation: str
    ai_mode: str
    job: JobOut
    updated_at: datetime


class SourceStatusReport(BaseModel):
    source: str
    status: str  # "ok" | "requires_credentials" | "manual_only" | "error" | "skipped"
    jobs_found: int = 0
    jobs_added: int = 0
    duplicates_skipped: int = 0
    message: str = ""
    discovery_url: Optional[str] = None


class JobSearchResponse(BaseModel):
    total_found: int
    new_jobs_added: int
    duplicates_skipped: int
    matches_computed: int
    source_reports: list[SourceStatusReport]
    jobs: list[JobOut]
