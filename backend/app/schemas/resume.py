"""Resume and candidate profile schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class SkillsSection(BaseModel):
    technical: list[str] = Field(default_factory=list)
    soft: list[str] = Field(default_factory=list)


class EducationEntry(BaseModel):
    degree: Optional[str] = None
    institution: Optional[str] = None
    field_of_study: Optional[str] = None
    start_year: Optional[str] = None
    end_year: Optional[str] = None
    grade: Optional[str] = None


class ExperienceEntry(BaseModel):
    title: Optional[str] = None
    company: Optional[str] = None
    location: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    description: Optional[str] = None
    highlights: list[str] = Field(default_factory=list)


class ProjectEntry(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    technologies: list[str] = Field(default_factory=list)
    url: Optional[str] = None
    highlights: list[str] = Field(default_factory=list)


class ParsedResumeData(BaseModel):
    """Structured resume output extracted by Resume Intelligence Agent."""

    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    current_city: Optional[str] = None
    summary: Optional[str] = None
    skills: SkillsSection = Field(default_factory=SkillsSection)
    education: list[EducationEntry] = Field(default_factory=list)
    experience: list[ExperienceEntry] = Field(default_factory=list)
    internships: list[ExperienceEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    total_experience_years: Optional[float] = None


class ResumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    content_type: str
    file_size_bytes: int
    parsed_content: dict[str, Any]
    ai_mode: str
    is_primary: bool
    created_at: datetime


class CandidateProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    current_city: Optional[str] = None
    summary: Optional[str] = None
    experience_level: Optional[str] = None
    total_experience_years: Optional[float] = None
    notice_period: Optional[str] = None
    availability: Optional[str] = None
    willing_to_relocate: Optional[bool] = None
    current_salary_lpa: Optional[str] = None
    expected_salary_lpa: Optional[str] = None
    skills: SkillsSection = Field(default_factory=SkillsSection)
    education: list[dict[str, Any]] = Field(default_factory=list)
    experience: list[dict[str, Any]] = Field(default_factory=list)
    internships: list[dict[str, Any]] = Field(default_factory=list)
    projects: list[dict[str, Any]] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    preferences: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime


class CandidateProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=150)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=40)
    current_city: Optional[str] = Field(default=None, max_length=120)
    summary: Optional[str] = Field(default=None, max_length=2000)
    experience_level: Optional[str] = Field(default=None, max_length=60)
    total_experience_years: Optional[float] = Field(default=None, ge=0, le=60)
    notice_period: Optional[str] = Field(default=None, max_length=80)
    availability: Optional[str] = Field(default=None, max_length=120)
    willing_to_relocate: Optional[bool] = None
    current_salary_lpa: Optional[str] = Field(default=None, max_length=40)
    expected_salary_lpa: Optional[str] = Field(default=None, max_length=40)
    skills: Optional[SkillsSection] = None
    education: Optional[list[dict[str, Any]]] = None
    experience: Optional[list[dict[str, Any]]] = None
    internships: Optional[list[dict[str, Any]]] = None
    projects: Optional[list[dict[str, Any]]] = None
    certifications: Optional[list[str]] = None
    achievements: Optional[list[str]] = None
    preferences: Optional[dict[str, Any]] = None


class JobPreferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    preferred_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    currency: str = "INR"
    employment_type: Optional[str] = None
    work_mode: Optional[str] = None
    notice_period: Optional[str] = None
    willing_to_relocate: bool = True
    updated_at: datetime


class JobPreferenceUpdate(BaseModel):
    preferred_roles: Optional[list[str]] = None
    preferred_locations: Optional[list[str]] = None
    salary_min: Optional[int] = Field(default=None, ge=0)
    salary_max: Optional[int] = Field(default=None, ge=0)
    currency: Optional[str] = Field(default=None, max_length=10)
    employment_type: Optional[str] = Field(default=None, max_length=60)
    work_mode: Optional[str] = Field(default=None, max_length=40)
    notice_period: Optional[str] = Field(default=None, max_length=80)
    willing_to_relocate: Optional[bool] = None
