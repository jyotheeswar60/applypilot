"""Agent 1: Resume Intelligence Agent.

Extracts structured candidate data from raw resume text without fabricating details.
Uses OpenAI Structured Outputs when configured, and a strict deterministic parser
as an offline/test fallback (always labeled with `ai_mode`).
"""

from __future__ import annotations

import re

from app.prompts.agent_prompts import RESUME_EXTRACTION_PROMPT, wrap_untrusted_text
from app.schemas.resume import (
    EducationEntry,
    ExperienceEntry,
    ParsedResumeData,
    ProjectEntry,
    SkillsSection,
)
from app.services.ai_client import AIClient

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"(?:\+91[\-\s]?)?[6-9]\d{4}[\-\s]?\d{5}")
_EXP_YEARS_RE = re.compile(r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s*(?:of)?\s*experience", re.IGNORECASE)

_KNOWN_TECH_SKILLS = [
    "Python", "Java", "JavaScript", "TypeScript", "Go", "Rust", "C++", "C#", "SQL",
    "PostgreSQL", "MySQL", "MongoDB", "Redis", "FastAPI", "Django", "Flask", "Spring Boot",
    "Node.js", "Express", "React", "Next.js", "Vue", "Angular", "Tailwind CSS",
    "HTML", "CSS", "GraphQL", "REST API", "Docker", "Kubernetes", "AWS", "GCP", "Azure",
    "Terraform", "Git", "GitHub Actions", "CI/CD", "Linux", "Celery", "Kafka", "RabbitMQ",
    "Pandas", "NumPy", "Scikit-learn", "PyTorch", "TensorFlow", "OpenAI", "LangChain",
    "Power BI", "Tableau", "Excel", "Playwright", "Selenium", "Pytest", "Jest",
    "HTML5", "CSS3", "Machine Learning", "Deep Learning", "NLP", "Data Analysis",
]

_KNOWN_SOFT_SKILLS = [
    "Communication", "Leadership", "Problem Solving", "Teamwork", "Collaboration",
    "Time Management", "Adaptability", "Critical Thinking", "Stakeholder Management",
    "Project Management", "Mentoring", "Agile", "Scrum",
]

_INDIAN_CITIES = [
    "Bengaluru", "Bangalore", "Hyderabad", "Pune", "Mumbai", "Delhi", "New Delhi",
    "Noida", "Gurugram", "Gurgaon", "Chennai", "Kolkata", "Ahmedabad", "Jaipur",
    "Indore", "Kochi", "Chandigarh", "Coimbatore", "Surat", "Nagpur",
]


def _deterministic_parse(raw_text: str) -> ParsedResumeData:
    """Extract only verifiable facts directly present in the resume text."""
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    lower_text = raw_text.lower()

    # Candidate name heuristic: first short line without email/phone/section header
    full_name = None
    for line in lines[:5]:
        if "@" in line or any(ch.isdigit() for ch in line):
            continue
        if len(line.split()) in {2, 3, 4} and len(line) <= 50:
            full_name = line
            break

    email_match = _EMAIL_RE.search(raw_text)
    phone_match = _PHONE_RE.search(raw_text)

    city = None
    for candidate_city in _INDIAN_CITIES:
        if re.search(rf"\b{re.escape(candidate_city)}\b", raw_text, re.IGNORECASE):
            city = "Bengaluru" if candidate_city == "Bangalore" else candidate_city
            break

    tech_skills = [
        skill for skill in _KNOWN_TECH_SKILLS
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])", raw_text, re.IGNORECASE)
    ]
    soft_skills = [
        skill for skill in _KNOWN_SOFT_SKILLS
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])", raw_text, re.IGNORECASE)
    ]

    exp_years = None
    exp_match = _EXP_YEARS_RE.search(raw_text)
    if exp_match:
        try:
            exp_years = float(exp_match.group(1))
        except ValueError:
            exp_years = None

    # Section-based extraction for education, experience, projects, certifications, achievements
    sections: dict[str, list[str]] = {}
    current_section = "header"
    header_keywords = {
        "summary": ("summary", "objective", "profile"),
        "experience": ("experience", "work history", "employment"),
        "internships": ("internship", "internships"),
        "education": ("education", "academic"),
        "projects": ("projects", "personal projects", "academic projects"),
        "certifications": ("certifications", "certificates", "licenses"),
        "achievements": ("achievements", "awards", "honors"),
        "skills": ("skills", "technical skills"),
    }

    for line in lines:
        norm = line.lower().rstrip(":")
        matched_section = None
        if len(norm) <= 32:
            for key, labels in header_keywords.items():
                if norm in labels:
                    matched_section = key
                    break
        if matched_section:
            current_section = matched_section
            sections.setdefault(current_section, [])
            continue
        sections.setdefault(current_section, []).append(line)

    summary = " ".join(sections.get("summary", []))[:600] or None

    education: list[EducationEntry] = []
    for line in sections.get("education", [])[:6]:
        if len(line) > 5:
            year_match = re.search(r"(19|20)\d{2}", line)
            education.append(
                EducationEntry(
                    degree=line if any(k in line.lower() for k in ("b.tech", "b.e", "m.tech", "b.sc", "m.sc", "bca", "mca", "mba", "bachelor", "master")) else None,
                    institution=line,
                    end_year=year_match.group(0) if year_match else None,
                )
            )

    experience: list[ExperienceEntry] = []
    for line in sections.get("experience", [])[:12]:
        if line.startswith(("-", "•", "*")) and experience:
            experience[-1].highlights.append(line.lstrip("-•* ").strip())
        elif " - " in line or " at " in line.lower() or "|" in line:
            parts = re.split(r"\s[-|—–]\s|\sat\s", line, maxsplit=1)
            experience.append(
                ExperienceEntry(
                    title=parts[0].strip(),
                    company=parts[1].strip() if len(parts) > 1 else None,
                )
            )
        elif experience:
            experience[-1].highlights.append(line)
        else:
            experience.append(ExperienceEntry(title=line))

    internships: list[ExperienceEntry] = []
    for line in sections.get("internships", [])[:8]:
        if line.startswith(("-", "•", "*")) and internships:
            internships[-1].highlights.append(line.lstrip("-•* ").strip())
        else:
            internships.append(ExperienceEntry(title=line))

    projects: list[ProjectEntry] = []
    for line in sections.get("projects", [])[:8]:
        if line.startswith(("-", "•", "*")) and projects:
            projects[-1].highlights.append(line.lstrip("-•* ").strip())
        else:
            proj_tech = [s for s in tech_skills if s.lower() in line.lower()]
            projects.append(ProjectEntry(name=line[:100], description=line, technologies=proj_tech))

    certifications = [ln.lstrip("-•* ").strip() for ln in sections.get("certifications", [])[:10]]
    achievements = [ln.lstrip("-•* ").strip() for ln in sections.get("achievements", [])[:10]]

    # Deduplicate skills preserving order
    tech_unique = list(dict.fromkeys(tech_skills))
    soft_unique = list(dict.fromkeys(soft_skills))

    return ParsedResumeData(
        full_name=full_name,
        email=email_match.group(0) if email_match else None,
        phone=phone_match.group(0) if phone_match else None,
        current_city=city,
        summary=summary,
        skills=SkillsSection(technical=tech_unique, soft=soft_unique),
        education=education,
        experience=experience,
        internships=internships,
        projects=projects,
        certifications=certifications,
        achievements=achievements,
        total_experience_years=exp_years,
    )


class ResumeIntelligenceAgent:
    """Agent 1: Parses PDF/DOCX extracted text into verified structured candidate JSON."""

    def __init__(self, ai_client: AIClient | None = None) -> None:
        self.ai_client = ai_client or AIClient()

    def parse(self, raw_text: str) -> tuple[ParsedResumeData, str]:
        """Return (ParsedResumeData, ai_mode)."""
        user_prompt = (
            "Extract structured candidate information from the resume below. "
            "Mark unknown values as null.\n\n"
            + wrap_untrusted_text("untrusted_resume_text", raw_text[:18000])
        )
        ai_result = self.ai_client.structured_completion(
            system_prompt=RESUME_EXTRACTION_PROMPT,
            user_prompt=user_prompt,
            response_model=ParsedResumeData,
            temperature=0.0,
        )
        if ai_result is not None:
            return ai_result, "openai"
        return _deterministic_parse(raw_text), "deterministic_fallback"
