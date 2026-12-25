"""Agent 6: Cover Letter Agent.

Generates personalized, factually grounded cover letters referencing verified candidate
skills, experience, and projects only.
"""

from __future__ import annotations

import json
from typing import Any

from app.models.job import Job
from app.prompts.agent_prompts import COVER_LETTER_PROMPT, wrap_untrusted_text
from app.services.ai_client import AIClient


class CoverLetterAgent:
    """Agent 6: Writes personalized cover letters without fictional claims."""

    def __init__(self, ai_client: AIClient | None = None) -> None:
        self.ai_client = ai_client or AIClient()

    def generate(
        self,
        *,
        profile: dict[str, Any],
        job: Job,
        matched_skills: list[str],
        tone: str = "professional",
    ) -> tuple[str, str]:
        """Return (cover_letter_text, ai_mode). Supports tones: professional, concise, enthusiastic."""
        norm_tone = tone.lower().strip() if tone else "professional"
        if norm_tone not in {"professional", "concise", "enthusiastic", "entry_level", "experienced"}:
            norm_tone = "professional"
        candidate_name = profile.get("full_name") or "Candidate"
        if self.ai_client.is_available:
            safe_profile = {
                "full_name": candidate_name,
                "current_city": profile.get("current_city"),
                "summary": profile.get("summary"),
                "total_experience_years": profile.get("total_experience_years"),
                "skills": profile.get("skills"),
                "experience": (profile.get("experience") or [])[:3],
                "projects": (profile.get("projects") or [])[:3],
                "education": (profile.get("education") or [])[:2],
            }
            prompt = (
                f"Tone: {norm_tone}\n"
                f"Company: {job.company}\nJob Title: {job.title}\nLocation: {job.location}\n"
                f"Verified Candidate Information:\n{json.dumps(safe_profile, default=str)}\n"
                f"Matched Skills: {', '.join(matched_skills)}\n\n"
                + wrap_untrusted_text("untrusted_job_description", (job.description or "")[:5000])
            )
            ai_text = self.ai_client.text_completion(
                system_prompt=COVER_LETTER_PROMPT,
                user_prompt=prompt,
                temperature=0.35,
                max_tokens=700,
            )
            if ai_text:
                return ai_text, "openai"

        # Grounded deterministic cover letter templates by tone
        skills_list = matched_skills or (profile.get("skills") or {}).get("technical", [])[:5]
        skills_phrase = ", ".join(skills_list[:6]) if skills_list else "the core technologies listed in the role"
        projects = profile.get("projects") or []
        experience = profile.get("experience") or []

        if norm_tone == "concise":
            lines = [
                f"Dear {job.company} Hiring Team,",
                "",
                f"I am applying for the {job.title} role at {job.company}. My verified experience includes {skills_phrase}.",
            ]
            if experience:
                top_exp = experience[0]
                comp = f" at {top_exp['company']}" if top_exp.get("company") else ""
                lines.append(f"Most recently, I served as {top_exp.get('title') or 'a team member'}{comp}.")
            elif projects:
                lines.append(f"A relevant highlight is my project {projects[0].get('name') or 'below'}.")
            lines.extend(["", "Thank you for considering my application.", "", "Best regards,", candidate_name])
            return "\n".join(lines), "deterministic_fallback"

        opener = (
            f"I am genuinely excited to apply for the {job.title} role at {job.company}"
            if norm_tone == "enthusiastic"
            else f"As an aspiring professional eager to contribute from day one, I am applying for the {job.title} role at {job.company}"
            if norm_tone == "entry_level"
            else f"With hands-on experience delivering reliable outcomes, I am writing to apply for the {job.title} role at {job.company}"
            if norm_tone == "experienced"
            else f"I am writing to express my interest in the {job.title} position at {job.company}"
        )
        lines = [
            f"Dear {job.company} Hiring Team,",
            "",
            (
                opener
                + (f" ({job.location})" if job.location else "")
                + f". My background aligns with this opportunity through verified skills in {skills_phrase}."
            ),
            "",
        ]
        if experience:
            top_exp = experience[0]
            role = top_exp.get("title") or "my recent role"
            comp = f" at {top_exp['company']}" if top_exp.get("company") else ""
            lines.append(
                f"Most recently, I worked as {role}{comp}, where I applied practical problem-solving and engineering fundamentals to deliver reliable outcomes."
            )
            lines.append("")
        if projects:
            proj = projects[0]
            proj_name = proj.get("name") or "a recent technical project"
            lines.append(
                f"Additionally, I built {proj_name}, which demonstrates my hands-on ability to take ideas from design through execution."
            )
            lines.append("")

        closing = (
            f"I would be thrilled to speak with your team about how I can contribute to {job.company}'s upcoming goals. Thank you for your time and consideration!"
            if norm_tone == "enthusiastic"
            else f"I would welcome the opportunity to discuss how my background can contribute to {job.company}. Thank you for your time and consideration."
        )
        lines.extend(["", closing, "", "Sincerely,", candidate_name])
        return "\n".join([l for l in lines if l != "" or True]).replace("\n\n\n", "\n\n"), "deterministic_fallback"
