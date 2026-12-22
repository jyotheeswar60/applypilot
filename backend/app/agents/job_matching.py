"""Agent 4: Job Matching Agent.

Calculates an explainable 0-100 compatibility score using the exact required formula:
- Skills compatibility: 35%
- Experience compatibility: 20%
- Job title compatibility: 15%
- Location compatibility: 10%
- Education compatibility: 10%
- Salary and preferences: 10%
"""

from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy.orm import Session

from app.agents.job_discovery import extract_skills_from_description
from app.models.job import Job, JobMatch
from app.prompts.agent_prompts import JOB_MATCHING_PROMPT, wrap_untrusted_text
from app.schemas.job import JobMatchResult
from app.services.ai_client import AIClient

_MIN_YEARS_RE = re.compile(r"(\d+)\s*(?:\+|to|-|–)?\s*\d*\s*(?:years?|yrs?)", re.IGNORECASE)


def _norm_tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9+#.]+", (text or "").lower()) if len(t) >= 2}


def _recommendation_for_score(score: int) -> str:
    if score >= 80:
        return "Strong match"
    if score >= 65:
        return "Good match"
    if score >= 45:
        return "Moderate match"
    return "Low match"


class JobMatchingAgent:
    """Agent 4: Scores jobs against a candidate profile using weighted criteria."""

    WEIGHTS = {
        "skills": 35.0,
        "experience": 20.0,
        "title": 15.0,
        "location": 10.0,
        "education": 10.0,
        "preferences": 10.0,
    }

    def __init__(self, ai_client: AIClient | None = None) -> None:
        self.ai_client = ai_client or AIClient()

    def compute_match(
        self,
        *,
        profile: dict[str, Any],
        preferences: dict[str, Any],
        job: Job,
    ) -> tuple[JobMatchResult, str]:
        """Compute weighted match score + explainable reasoning. Returns (JobMatchResult, ai_mode)."""
        candidate_skills = list(
            dict.fromkeys(
                [
                    *(profile.get("skills", {}).get("technical") or []),
                    *(profile.get("skills", {}).get("soft") or []),
                ]
            )
        )
        cand_lower_map = {s.lower(): s for s in candidate_skills}

        job_skills = job.required_skills or extract_skills_from_description(f"{job.title} {job.description}")
        matched_skills: list[str] = []
        missing_skills: list[str] = []
        for req in job_skills:
            if req.lower() in cand_lower_map:
                matched_skills.append(req)
            else:
                missing_skills.append(req)

        # 1. Skills (35%)
        if job_skills:
            skills_ratio = len(matched_skills) / len(job_skills)
        else:
            jd_tokens = _norm_tokens(job.description)
            hit_count = sum(1 for s in candidate_skills if s.lower() in jd_tokens)
            skills_ratio = min(1.0, hit_count / max(1, min(len(candidate_skills), 6))) if candidate_skills else 0.3
        skills_score = round(skills_ratio * self.WEIGHTS["skills"], 2)

        # 2. Experience (20%)
        cand_years = profile.get("total_experience_years")
        req_years = None
        exp_text = f"{job.experience or ''} {job.description[:600]}"
        match = _MIN_YEARS_RE.search(exp_text)
        if match:
            try:
                req_years = float(match.group(1))
            except ValueError:
                req_years = None

        if req_years is None:
            exp_ratio = 0.85 if cand_years is not None else 0.65
            experience_match = True
        elif cand_years is None:
            exp_ratio = 0.5
            experience_match = False
        elif cand_years >= req_years:
            exp_ratio = 1.0
            experience_match = True
        elif cand_years >= max(0, req_years - 1):
            exp_ratio = 0.75
            experience_match = True
        else:
            exp_ratio = max(0.2, cand_years / req_years)
            experience_match = False
        experience_score = round(exp_ratio * self.WEIGHTS["experience"], 2)

        # 3. Job Title compatibility (15%)
        preferred_roles = preferences.get("preferred_roles") or []
        role_tokens: set[str] = set()
        for r in preferred_roles:
            role_tokens |= _norm_tokens(r)
        for exp in profile.get("experience") or []:
            role_tokens |= _norm_tokens(exp.get("title") or "")
        job_title_tokens = _norm_tokens(job.title)
        if role_tokens and job_title_tokens:
            overlap = len(role_tokens & job_title_tokens) / len(job_title_tokens)
            title_ratio = min(1.0, overlap * 1.4)
        else:
            title_ratio = 0.5
        title_score = round(title_ratio * self.WEIGHTS["title"], 2)

        # 4. Location compatibility (10%)
        job_loc = (job.location or "").lower()
        pref_locs = [l.lower() for l in (preferences.get("preferred_locations") or [])]
        work_mode_pref = (preferences.get("work_mode") or "").lower()
        is_remote = (job.work_mode or "").lower() == "remote" or "remote" in job_loc
        city = (profile.get("current_city") or "").lower()

        if is_remote and (not work_mode_pref or work_mode_pref in {"remote", "any", "hybrid"}):
            loc_ratio = 1.0
            location_match = True
        elif any(loc in job_loc or loc == "india" for loc in pref_locs if loc):
            loc_ratio = 1.0
            location_match = True
        elif city and city in job_loc:
            loc_ratio = 1.0
            location_match = True
        elif preferences.get("willing_to_relocate"):
            loc_ratio = 0.7
            location_match = True
        else:
            loc_ratio = 0.25
            location_match = False
        location_score = round(loc_ratio * self.WEIGHTS["location"], 2)

        # 5. Education (10%)
        has_education = bool(profile.get("education"))
        edu_ratio = 1.0 if has_education else 0.5
        edu_score = round(edu_ratio * self.WEIGHTS["education"], 2)

        # 6. Salary and preferences (10%)
        pref_ratio = 0.75
        if work_mode_pref and work_mode_pref != "any" and job.work_mode:
            pref_ratio = 1.0 if job.work_mode.lower() == work_mode_pref else 0.45
        pref_min = preferences.get("salary_min")
        if pref_min is not None and job.salary_max is not None:
            if job.salary_max >= pref_min:
                pref_ratio = min(1.0, pref_ratio + 0.15)
            else:
                pref_ratio = max(0.2, pref_ratio - 0.35)
        pref_score = round(pref_ratio * self.WEIGHTS["preferences"], 2)

        total_score = int(
            round(min(100.0, max(0.0, skills_score + experience_score + title_score + location_score + edu_score + pref_score)))
        )
        recommendation = _recommendation_for_score(total_score)

        reason = (
            f"{recommendation} ({total_score}/100): matched {len(matched_skills)} of {len(job_skills) or len(matched_skills)} "
            f"identified skills; experience match={'yes' if experience_match else 'partial/no'}; "
            f"location match={'yes' if location_match else 'no'}."
        )
        component_scores = {
            "skills": skills_score,
            "experience": experience_score,
            "title": title_score,
            "location": location_score,
            "education": edu_score,
            "preferences": pref_score,
        }

        deterministic = JobMatchResult(
            match_score=total_score,
            matched_skills=matched_skills,
            missing_skills=missing_skills,
            experience_match=experience_match,
            location_match=location_match,
            recommendation=recommendation,
            reason=reason,
            component_scores=component_scores,
        )

        # Optional AI refinement for richer explanation while preserving factual bounds
        if self.ai_client.is_available:
            ai_prompt = (
                f"Candidate profile (JSON):\n{json.dumps({'skills': candidate_skills, 'years': cand_years, 'city': profile.get('current_city'), 'education': profile.get('education', [])[:3], 'roles': preferred_roles})}\n\n"
                f"Baseline deterministic calculation: {deterministic.model_dump_json()}\n\n"
                f"Job Title: {job.title}\nCompany: {job.company}\nLocation: {job.location}\n"
                + wrap_untrusted_text("untrusted_job_description", (job.description or "")[:6000])
            )
            ai_result = self.ai_client.structured_completion(
                system_prompt=JOB_MATCHING_PROMPT,
                user_prompt=ai_prompt,
                response_model=JobMatchResult,
                temperature=0.1,
            )
            if ai_result is not None:
                ai_result.component_scores = component_scores
                return ai_result, "openai"

        return deterministic, "deterministic_fallback"

    def score_and_save(
        self,
        db: Session,
        *,
        user_id: str,
        profile: dict[str, Any],
        preferences: dict[str, Any],
        job: Job,
    ) -> JobMatch:
        result, ai_mode = self.compute_match(profile=profile, preferences=preferences, job=job)
        existing = (
            db.query(JobMatch)
            .filter(JobMatch.user_id == user_id, JobMatch.job_id == job.id)
            .first()
        )
        if existing is None:
            existing = JobMatch(
                user_id=user_id,
                job_id=job.id,
                match_score=result.match_score,
                component_scores=result.component_scores,
                matching_skills=result.matched_skills,
                missing_skills=result.missing_skills,
                experience_match=result.experience_match,
                location_match=result.location_match,
                recommendation=result.recommendation,
                explanation=result.reason,
                ai_mode=ai_mode,
            )
            db.add(existing)
        else:
            existing.match_score = result.match_score
            existing.component_scores = result.component_scores
            existing.matching_skills = result.matched_skills
            existing.missing_skills = result.missing_skills
            existing.experience_match = result.experience_match
            existing.location_match = result.location_match
            existing.recommendation = result.recommendation
            existing.explanation = result.reason
            existing.ai_mode = ai_mode
        db.commit()
        db.refresh(existing)
        return existing
