"""Tests for weighted job matching (35/20/15/10/10/10), deduplication, and document generation."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.agents.cover_letter import CoverLetterAgent
from app.agents.job_discovery import JobDiscoveryAgent
from app.agents.job_matching import JobMatchingAgent
from app.agents.resume_optimization import ResumeOptimizationAgent
from app.connectors.base import ConnectorSearchResult, DiscoveredJob, JobPlatformConnector
from app.models.job import Job
from app.schemas.job import JobSearchRequest
from app.services.document_generator import (
    generate_cover_letter_docx,
    generate_cover_letter_pdf,
    generate_resume_docx,
    generate_resume_pdf,
)


class _MockConnector(JobPlatformConnector):
    platform = "mock_ats"
    display_name = "Mock ATS"
    supports_discovery = True
    supports_api_apply = True

    def credentials_configured(self) -> bool:
        return True

    def search_jobs(self, params):
        job = DiscoveredJob(
            external_id="1",
            title="Senior Python Backend Engineer",
            company="FinTech India",
            location="Bengaluru",
            description="Looking for Python, FastAPI, PostgreSQL, Docker, Kubernetes with 3+ years experience.",
            source="mock_ats",
            job_url="https://example.com/jobs/1",
            work_mode="hybrid",
        )
        # Deliberately include duplicate entry
        return ConnectorSearchResult(source="mock_ats", status="ok", jobs=[job, job])


def test_deduplication_prevents_duplicate_jobs(db_session: Session) -> None:
    agent = JobDiscoveryAgent(connectors={"mock_ats": _MockConnector()})
    jobs, added, dupes, reports = agent.search_and_store(
        db_session, JobSearchRequest(query="Python", sources=["mock_ats"])
    )
    assert len(jobs) == 1
    assert added == 1
    assert dupes == 1
    assert reports[0].status == "ok"


def test_matching_formula_and_no_fabrication() -> None:
    job = Job(
        id="job-1",
        fingerprint="fp-1",
        title="Python Backend Engineer",
        company="Acme India",
        location="Bengaluru",
        description="Build APIs using Python, FastAPI, SQL, Docker, AWS. 2+ years experience.",
        required_skills=["Python", "FastAPI", "SQL", "Docker", "AWS"],
        source="greenhouse",
        job_url="https://example.com/j1",
        work_mode="hybrid",
    )
    profile = {
        "full_name": "Karan Mehta",
        "email": "karan@example.com",
        "current_city": "Bengaluru",
        "total_experience_years": 3.0,
        "skills": {"technical": ["Python", "FastAPI", "SQL"], "soft": ["Communication"]},
        "education": [{"degree": "B.Tech", "institution": "IIT Bombay"}],
        "experience": [{"title": "Backend Engineer", "company": "StartupX"}],
        "projects": [{"name": "API Service", "technologies": ["Python", "FastAPI"]}],
    }
    prefs = {
        "preferred_roles": ["Python Backend Engineer"],
        "preferred_locations": ["Bengaluru"],
        "work_mode": "hybrid",
        "willing_to_relocate": True,
    }

    match_res, mode = JobMatchingAgent().compute_match(profile=profile, preferences=prefs, job=job)
    assert mode == "deterministic_fallback"
    assert 65 <= match_res.match_score <= 100
    assert set(match_res.matched_skills) == {"Python", "FastAPI", "SQL"}
    assert set(match_res.missing_skills) == {"Docker", "AWS"}
    assert sum(match_res.component_scores.values()) == float(match_res.match_score) or abs(sum(match_res.component_scores.values()) - match_res.match_score) <= 1

    # Resume optimizer must NOT fabricate Docker or AWS
    tailored, _ = ResumeOptimizationAgent().optimize(profile=profile, job=job, matched_skills=match_res.matched_skills)
    assert "Docker" not in tailored["skills"]["technical"]
    assert "AWS" not in tailored["skills"]["technical"]

    # Cover letter & document generation
    cl_text, _ = CoverLetterAgent().generate(profile=profile, job=job, matched_skills=match_res.matched_skills)
    assert "Acme India" in cl_text
    assert generate_resume_pdf(tailored).startswith(b"%PDF")
    assert generate_resume_docx(tailored).startswith(b"PK\x03\x04")
    assert generate_cover_letter_pdf(cl_text, "Karan Mehta").startswith(b"%PDF")
    assert generate_cover_letter_docx(cl_text, "Karan Mehta").startswith(b"PK\x03\x04")


def test_skill_gaps_endpoint_and_email_noop(client) -> None:
    from app.services.email_service import send_email_notification
    from tests.conftest import register_and_auth

    _, auth = register_and_auth(client, name="Gap User", email="gap@example.com")
    r = client.post(
        "/api/v1/jobs/import",
        headers={"Authorization": auth},
        json={
            "title": "DevOps Engineer",
            "company": "Cloud India",
            "location": "Bengaluru",
            "description": "Requires Docker, Kubernetes, AWS, Terraform, Python.",
            "source": "linkedin",
            "job_url": "https://example.com/linkedin/devops-1",
        },
    )
    assert r.status_code == 201

    gaps = client.get("/api/v1/jobs/skill-gaps?limit=5", headers={"Authorization": auth})
    assert gaps.status_code == 200, gaps.text
    body = gaps.json()
    assert body["total_jobs_analyzed"] == 1
    assert len(body["top_missing_skills"]) > 0
    # Unconfigured SMTP returns False gracefully without raising
    assert send_email_notification(to_email="gap@example.com", subject="Test", body="Hello") is False
