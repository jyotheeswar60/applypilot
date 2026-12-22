"""Agent 2: Candidate Profile Agent.

Manages structured candidate profiles, syncs extracted resume facts without overwriting
user-entered values unexpectedly, encrypts sensitive fields, and stores job preferences.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.security import decrypt_field, encrypt_field
from app.models.resume import CandidateProfile, JobPreference
from app.models.user import User
from app.schemas.resume import CandidateProfileUpdate, JobPreferenceUpdate, ParsedResumeData


class CandidateProfileAgent:
    """Agent 2: Maintains verified candidate profile and job preferences."""

    def get_or_create_profile(self, db: Session, user: User) -> CandidateProfile:
        profile = db.query(CandidateProfile).filter(CandidateProfile.user_id == user.id).first()
        if profile is None:
            profile = CandidateProfile(
                user_id=user.id,
                full_name=user.name,
                email=user.email,
                phone=user.phone,
                skills={"technical": [], "soft": []},
                education=[],
                experience=[],
                internships=[],
                projects=[],
                certifications=[],
                achievements=[],
                preferences={},
            )
            db.add(profile)
            db.commit()
            db.refresh(profile)
        return profile

    def get_or_create_preferences(self, db: Session, user_id: str) -> JobPreference:
        prefs = db.query(JobPreference).filter(JobPreference.user_id == user_id).first()
        if prefs is None:
            prefs = JobPreference(
                user_id=user_id,
                preferred_roles=[],
                preferred_locations=["India"],
                currency="INR",
                willing_to_relocate=True,
            )
            db.add(prefs)
            db.commit()
            db.refresh(prefs)
        return prefs

    def apply_parsed_resume(self, db: Session, user: User, parsed: ParsedResumeData) -> CandidateProfile:
        profile = self.get_or_create_profile(db, user)
        data = parsed.model_dump()

        if data.get("full_name"):
            profile.full_name = data["full_name"]
        if data.get("email"):
            profile.email = data["email"]
        if data.get("phone"):
            profile.phone = encrypt_field(data["phone"])
        if data.get("current_city"):
            profile.current_city = data["current_city"]
        if data.get("summary"):
            profile.summary = data["summary"]
        if data.get("total_experience_years") is not None:
            profile.total_experience_years = data["total_experience_years"]

        # Merge skills without dropping existing user edits
        existing_tech = (profile.skills or {}).get("technical", [])
        existing_soft = (profile.skills or {}).get("soft", [])
        new_tech = data.get("skills", {}).get("technical", [])
        new_soft = data.get("skills", {}).get("soft", [])
        profile.skills = {
            "technical": list(dict.fromkeys([*existing_tech, *new_tech])),
            "soft": list(dict.fromkeys([*existing_soft, *new_soft])),
        }

        if data.get("education"):
            profile.education = data["education"]
        if data.get("experience"):
            profile.experience = data["experience"]
        if data.get("internships"):
            profile.internships = data["internships"]
        if data.get("projects"):
            profile.projects = data["projects"]
        if data.get("certifications"):
            profile.certifications = data["certifications"]
        if data.get("achievements"):
            profile.achievements = data["achievements"]

        db.commit()
        db.refresh(profile)
        return profile

    def update_profile(self, db: Session, user: User, payload: CandidateProfileUpdate) -> CandidateProfile:
        profile = self.get_or_create_profile(db, user)
        updates = payload.model_dump(exclude_unset=True)

        for field_name, value in updates.items():
            if field_name in {"phone", "current_salary_lpa", "expected_salary_lpa"}:
                setattr(profile, field_name, encrypt_field(value))
            elif field_name == "skills" and value is not None:
                profile.skills = value
            else:
                setattr(profile, field_name, value)

        db.commit()
        db.refresh(profile)
        return profile

    def update_preferences(self, db: Session, user_id: str, payload: JobPreferenceUpdate) -> JobPreference:
        prefs = self.get_or_create_preferences(db, user_id)
        for field_name, value in payload.model_dump(exclude_unset=True).items():
            setattr(prefs, field_name, value)
        db.commit()
        db.refresh(prefs)
        return prefs

    def serialize_profile(self, profile: CandidateProfile) -> dict:
        """Return profile dictionary with encrypted fields safely decrypted for the owner."""
        return {
            "id": profile.id,
            "user_id": profile.user_id,
            "full_name": profile.full_name,
            "email": profile.email,
            "phone": decrypt_field(profile.phone),
            "current_city": profile.current_city,
            "summary": profile.summary,
            "experience_level": profile.experience_level,
            "total_experience_years": profile.total_experience_years,
            "notice_period": profile.notice_period,
            "availability": profile.availability,
            "willing_to_relocate": profile.willing_to_relocate,
            "current_salary_lpa": decrypt_field(profile.current_salary_lpa),
            "expected_salary_lpa": decrypt_field(profile.expected_salary_lpa),
            "skills": profile.skills or {"technical": [], "soft": []},
            "education": profile.education or [],
            "experience": profile.experience or [],
            "internships": profile.internships or [],
            "projects": profile.projects or [],
            "certifications": profile.certifications or [],
            "achievements": profile.achievements or [],
            "preferences": profile.preferences or {},
            "updated_at": profile.updated_at,
        }
