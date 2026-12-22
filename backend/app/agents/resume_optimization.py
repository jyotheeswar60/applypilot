"""Agent 5: Resume Optimization Agent.

Reorders and emphasizes existing verified candidate skills, experience, and projects
for a specific job description without fabricating any qualification.
"""

from __future__ import annotations

import copy
import json
from typing import Any

from app.models.job import Job
from app.prompts.agent_prompts import RESUME_OPTIMIZATION_PROMPT, wrap_untrusted_text
from app.schemas.resume import ParsedResumeData
from app.services.ai_client import AIClient


class ResumeOptimizationAgent:
    """Agent 5: Creates a job-tailored version of the candidate's verified resume."""

    def __init__(self, ai_client: AIClient | None = None) -> None:
        self.ai_client = ai_client or AIClient()

    def optimize(
        self,
        *,
        profile: dict[str, Any],
        job: Job,
        matched_skills: list[str],
    ) -> tuple[dict[str, Any], str]:
        """Return (tailored_resume_dict, ai_mode). Never invents new facts."""
        base_resume = {
            "full_name": profile.get("full_name"),
            "email": profile.get("email"),
            "phone": profile.get("phone"),
            "current_city": profile.get("current_city"),
            "summary": profile.get("summary"),
            "skills": copy.deepcopy(profile.get("skills") or {"technical": [], "soft": []}),
            "education": copy.deepcopy(profile.get("education") or []),
            "experience": copy.deepcopy(profile.get("experience") or []),
            "internships": copy.deepcopy(profile.get("internships") or []),
            "projects": copy.deepcopy(profile.get("projects") or []),
            "certifications": copy.deepcopy(profile.get("certifications") or []),
            "achievements": copy.deepcopy(profile.get("achievements") or []),
            "total_experience_years": profile.get("total_experience_years"),
        }

        if self.ai_client.is_available:
            prompt = (
                f"Target Job Title: {job.title}\nCompany: {job.company}\n"
                f"Verified Candidate Profile (ONLY source of truth):\n{json.dumps(base_resume, default=str)}\n\n"
                + wrap_untrusted_text("untrusted_job_description", (job.description or "")[:6000])
            )
            ai_result = self.ai_client.structured_completion(
                system_prompt=RESUME_OPTIMIZATION_PROMPT,
                user_prompt=prompt,
                response_model=ParsedResumeData,
                temperature=0.15,
            )
            if ai_result is not None:
                tailored = ai_result.model_dump()
                # Defense-in-depth: keep ONLY skills that existed in the verified profile
                allowed_tech = {s.lower() for s in base_resume["skills"].get("technical", [])}
                allowed_soft = {s.lower() for s in base_resume["skills"].get("soft", [])}
                tailored["skills"]["technical"] = [
                    s for s in tailored["skills"].get("technical", []) if s.lower() in allowed_tech
                ] or base_resume["skills"].get("technical", [])
                tailored["skills"]["soft"] = [
                    s for s in tailored["skills"].get("soft", []) if s.lower() in allowed_soft
                ] or base_resume["skills"].get("soft", [])
                return tailored, "openai"

        # Deterministic ATS-tailoring: reorder matching skills & relevant projects first
        matched_lower = {s.lower() for s in matched_skills}
        tech = base_resume["skills"].get("technical") or []
        prioritized_tech = [s for s in tech if s.lower() in matched_lower] + [
            s for s in tech if s.lower() not in matched_lower
        ]
        base_resume["skills"]["technical"] = prioritized_tech

        def _project_relevance(proj: dict[str, Any]) -> int:
            blob = f"{proj.get('name', '')} {proj.get('description', '')} {' '.join(proj.get('technologies') or [])}".lower()
            return sum(1 for s in matched_lower if s in blob)

        base_resume["projects"].sort(key=_project_relevance, reverse=True)

        if not base_resume.get("summary") and matched_skills:
            top_skills = ", ".join(matched_skills[:5])
            years = base_resume.get("total_experience_years")
            exp_phrase = f" with {years:g} years of experience" if years else ""
            base_resume["summary"] = (
                f"Candidate{exp_phrase} applying for the {job.title} role at {job.company}, "
                f"bringing verified experience in {top_skills}."
            )

        return base_resume, "deterministic_fallback"
