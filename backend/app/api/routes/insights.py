"""Skill Gap Roadmap & AI Interview Preparation routes (no fabrication, grounded in verified profile)."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.candidate_profile import CandidateProfileAgent
from app.core.access import require_registered_user
from app.core.database import get_db
from app.models.user import User
from app.services.resume_analyzer import ROLE_TAXONOMY, _extract_jd_keywords

router = APIRouter(prefix="/insights", tags=["Skill Gaps & Interview Prep"])
_profile_agent = CandidateProfileAgent()

_LEARNING_HINTS: dict[str, tuple[str, str, str]] = {
    "docker": ("Build & containerize a FastAPI or Node API with Dockerfile + docker-compose.", "Docker Official Get Started Guide", "Docker Certified Associate (optional)"),
    "kubernetes": ("Deploy a 2-service demo app locally with kind/minikube and health probes.", "Kubernetes Basics Tutorial", "CKAD (optional)"),
    "aws": ("Host a static site + serverless API + database using AWS Free Tier.", "AWS Skill Builder Cloud Essentials", "AWS Certified Cloud Practitioner"),
    "sql": ("Write 15 JOIN, GROUP BY, window function, and indexing queries on a sample DB.", "SQLBolt / Mode SQL Tutorial", "—"),
    "python": ("Build a CLI + REST API project with pytest unit tests and type hints.", "Official Python Tutorial & FastAPI Docs", "—"),
    "fastapi": ("Create a CRUD REST API with Pydantic validation, SQLite, and OpenAPI docs.", "FastAPI Official User Guide", "—"),
    "react": ("Build a responsive filterable dashboard app using hooks and REST fetch.", "react.dev Official Learn Guide", "—"),
    "typescript": ("Convert an existing JS app to strict TypeScript interfaces and generics.", "TypeScript Handbook", "—"),
    "postgresql": ("Model normalized tables with indexes and inspect EXPLAIN query plans.", "PostgreSQL Official Tutorial", "—"),
    "redis": ("Add response caching and simple rate-limiting to a local REST API.", "Redis University Free Courses", "—"),
    "git": ("Practice branching, rebasing, pull requests, and conflict resolution.", "Pro Git Book (Free)", "—"),
    "linux": ("Practice shell navigation, permissions, systemd services, and log grep.", "Linux Journey", "—"),
    "pytest": ("Add unit, fixture, and API integration tests reaching 80%+ route coverage.", "pytest Documentation", "—"),
    "selenium": ("Automate login/search smoke tests for a demo website using Page Objects.", "Selenium Official Docs", "—"),
    "power bi": ("Create a 3-page sales KPI dashboard using sample CSV data and DAX measures.", "Microsoft Learn Power BI Path", "PL-300 (optional)"),
    "tableau": ("Publish an interactive public portfolio workbook highlighting clear insights.", "Tableau Public Starter Training", "—"),
    "machine learning": ("Train, cross-validate, and evaluate a baseline classifier with scikit-learn.", "scikit-learn User Guide / Kaggle Learn", "—"),
}


class SkillRoadmapRequest(BaseModel):
    target_role: str = Field(default="", max_length=150)
    job_description: str = Field(default="", max_length=15000)


class InterviewPrepRequest(BaseModel):
    job_title: str = Field(default="", max_length=150)
    company: str = Field(default="", max_length=150)
    job_description: str = Field(default="", max_length=15000)


class InterviewFeedbackRequest(BaseModel):
    question: str = Field(..., min_length=5, max_length=1000)
    answer: str = Field(..., min_length=1, max_length=6000)
    target_skills: list[str] = Field(default_factory=list)


def _skill_set(profile: dict[str, Any]) -> tuple[list[str], set[str]]:
    skills = profile.get("skills") or {}
    raw = [str(s).strip() for s in (skills.get("technical") or []) + (skills.get("soft") or []) if str(s).strip()]
    unique = list(dict.fromkeys(raw))
    return unique, {s.lower() for s in unique}


@router.post("/skill-roadmap")
def build_skill_roadmap(
    payload: SkillRoadmapRequest,
    current_user: User = Depends(require_registered_user),
    db: Session = Depends(get_db),
) -> dict:
    """Compare verified profile skills against a target role or JD and produce an honest learning roadmap."""
    profile = _profile_agent.serialize_profile(_profile_agent.get_or_create_profile(db, current_user))
    user_skills, user_lower = _skill_set(profile)

    target_terms: list[str] = []
    matched_role_name = payload.target_role.strip()
    if payload.target_role.strip():
        rt = payload.target_role.strip().lower()
        for title, core, bonus, _ in ROLE_TAXONOMY:
            if any(word in title.lower() for word in rt.split() if len(word) >= 3) or rt in title.lower():
                matched_role_name = title
                target_terms.extend(core + bonus[:4])
                break
    if payload.job_description.strip():
        target_terms.extend(_extract_jd_keywords(payload.target_role, payload.job_description))
    if not target_terms:
        target_terms = ["python", "sql", "git", "rest api", "docker", "testing"]
        matched_role_name = matched_role_name or "General Software Role"

    ordered = list(dict.fromkeys(t.lower().strip() for t in target_terms if t.strip()))[:16]
    possessed = [t for t in ordered if t in user_lower or any(t in s for s in user_lower)]
    missing = [t for t in ordered if t not in possessed]

    roadmap: list[dict[str, str]] = []
    project_ideas: list[str] = []
    certifications: list[str] = []
    for idx, sk in enumerate(missing[:8], start=1):
        proj, resource, cert = _LEARNING_HINTS.get(
            sk,
            (
                f"Build a small hands-on mini-project demonstrating {sk.title()} fundamentals.",
                f"Official {sk.title()} documentation and free interactive tutorials",
                "—",
            ),
        )
        priority = "High" if idx <= 3 else "Medium"
        roadmap.append(
            {
                "step": str(idx),
                "skill": sk.upper() if len(sk) <= 3 else sk.title(),
                "priority": priority,
                "resource": resource,
                "practice_task": proj,
            }
        )
        if len(project_ideas) < 4:
            project_ideas.append(proj)
        if cert != "—" and cert not in certifications:
            certifications.append(cert)

    return {
        "target_role": matched_role_name,
        "possessed_skills": [s.upper() if len(s) <= 3 else s.title() for s in possessed],
        "missing_skills": [s.upper() if len(s) <= 3 else s.title() for s in missing],
        "your_skill_count": len(user_skills),
        "roadmap": roadmap,
        "project_ideas": project_ideas,
        "suggested_certifications": certifications,
        "note": "Roadmap is prioritized from actual role/JD requirements. Completing courses or certifications improves readiness but does not guarantee employment.",
    }


@router.post("/interview-prep")
def generate_interview_questions(
    payload: InterviewPrepRequest,
    current_user: User = Depends(require_registered_user),
    db: Session = Depends(get_db),
) -> dict:
    """Generate technical, HR, JD-based, and resume-based practice questions grounded strictly in verified profile facts."""
    profile = _profile_agent.serialize_profile(_profile_agent.get_or_create_profile(db, current_user))
    user_skills, _ = _skill_set(profile)
    exp = profile.get("experience") or []
    projects = profile.get("projects") or []
    role_label = payload.job_title.strip() or "your target role"
    company_label = payload.company.strip() or "the company"
    jd_kws = _extract_jd_keywords(payload.job_title, payload.job_description)[:6]

    technical: list[dict[str, str]] = []
    focus_skills = list(dict.fromkeys([*(jd_kws[:4]), *(s.lower() for s in user_skills[:4])]))[:5]
    if not focus_skills:
        focus_skills = ["problem solving", "data structures", "REST APIs"]
    for sk in focus_skills:
        lbl = sk.upper() if len(sk) <= 3 else sk.title()
        technical.append(
            {
                "category": "Technical",
                "question": f"How have you used {lbl} in practice, and what trade-offs or challenges did you handle?",
                "tip": f"Anchor your answer in a real example where you actually used {lbl}. State the problem, approach, and verified outcome.",
            }
        )

    resume_qs: list[dict[str, str]] = []
    if exp:
        top = exp[0]
        resume_qs.append(
            {
                "category": "Resume",
                "question": f"Walk me through your work as {top.get('title') or 'a team member'} at {top.get('company') or 'your recent company'}. What was your biggest contribution?",
                "tip": "Use the STAR format: Situation, Task, Action you personally took, and measurable Result (only real figures).",
            }
        )
    if projects:
        p = projects[0]
        resume_qs.append(
            {
                "category": "Resume",
                "question": f"Explain the architecture and key design choices behind your project '{p.get('name') or 'featured project'}'.",
                "tip": "Highlight technologies you actually wrote, bottlenecks you solved, and what you would improve next.",
            }
        )
    if not resume_qs:
        resume_qs.append(
            {
                "category": "Resume",
                "question": "Add a work experience role or project to your profile to unlock personalized resume-based questions. For now: describe a technical problem you solved recently.",
                "tip": "Be specific about tools used and lessons learned.",
            }
        )

    hr_qs = [
        {
            "category": "HR",
            "question": f"Why are you interested in the {role_label} position at {company_label}?",
            "tip": "Connect your genuine skills and career goals with what the role actually asks for in the job description.",
        },
        {
            "category": "HR",
            "question": "Tell me about a time you faced a tight deadline or disagreed with a teammate. How did you handle it?",
            "tip": "Keep tone collaborative: show clear communication, ownership, and a concrete resolution.",
        },
        {
            "category": "HR",
            "question": "Where do you want to grow technically over the next 12–18 months?",
            "tip": "Mention 1–2 real skills relevant to the role that you are actively strengthening.",
        },
    ]

    return {
        "job_title": role_label,
        "company": company_label,
        "technical_questions": technical,
        "resume_questions": resume_qs,
        "hr_questions": hr_qs,
        "note": "Practice prompts are grounded strictly in your saved profile and supplied JD — never invent past experiences during interviews.",
    }


@router.post("/interview-feedback")
def evaluate_interview_answer(
    payload: InterviewFeedbackRequest,
    _current_user: User = Depends(require_registered_user),
) -> dict:
    """Give transparent, deterministic feedback on a user-written mock interview answer."""
    ans = payload.answer.strip()
    words = ans.split()
    word_count = len(words)
    lower = ans.lower()

    has_numbers = bool(re.search(r"\b\d+(?:\.\d+)?%?\+?\b", lower))
    star_cues = [
        ("situation/context", any(k in lower for k in ("when", "while", "during", "project", "problem", "faced", "challenge"))),
        ("action taken", any(k in lower for k in ("i built", "i developed", "i created", "i fixed", "i designed", "i led", "i implemented", "i used", "i resolved"))),
        ("result/outcome", any(k in lower for k in ("result", "reduced", "improved", "increased", "saved", "delivered", "completed", "successfully", "faster", "outcome"))),
    ]
    star_hits = sum(1 for _, ok in star_cues if ok)
    skill_hits = [s for s in payload.target_skills if s.lower().strip() and s.lower().strip() in lower]

    score = 20
    if word_count >= 35:
        score += 20
    elif word_count >= 15:
        score += 10
    score += star_hits * 15
    if has_numbers:
        score += 10
    if skill_hits:
        score += min(10, len(skill_hits) * 5)
    score = max(0, min(100, score))

    strengths: list[str] = []
    improvements: list[str] = []
    if word_count >= 35:
        strengths.append("Good answer depth (concise yet detailed).")
    else:
        improvements.append(f"Answer is short ({word_count} words). Aim for 50–120 words with concrete context.")
    for label, ok in star_cues:
        if ok:
            strengths.append(f"Includes clear {label}.")
        else:
            improvements.append(f"Add clearer {label} (STAR structure).")
    if has_numbers:
        strengths.append("Includes real measurable numbers/outcomes.")
    else:
        improvements.append("Include a real metric if you have one (e.g., %, time saved, user count).")
    if payload.target_skills and not skill_hits:
        improvements.append(f"Consider mentioning relevant skills you genuinely used: {', '.join(payload.target_skills[:4])}.")

    return {
        "score": score,
        "word_count": word_count,
        "matched_skills": skill_hits,
        "strengths": strengths,
        "improvements": improvements,
        "note": "Feedback uses rule-based clarity & STAR-structure checks. Never fabricate metrics or experience.",
    }
