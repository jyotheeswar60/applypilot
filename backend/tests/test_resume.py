"""Tests for resume validation, DOCX extraction, and AI Resume Intelligence fallback."""

from __future__ import annotations

import io

from docx import Document
from fastapi.testclient import TestClient

from tests.conftest import register_and_auth


def _make_sample_docx() -> bytes:
    doc = Document()
    doc.add_paragraph("Ananya Verma")
    doc.add_paragraph("ananya.verma@example.com | +91 9876543210 | Bengaluru")
    doc.add_paragraph("Summary")
    doc.add_paragraph("Backend Engineer with 3 years of experience building scalable Python APIs.")
    doc.add_paragraph("Skills")
    doc.add_paragraph("Python, FastAPI, PostgreSQL, SQL, Redis, Docker, Communication, Leadership")
    doc.add_paragraph("Education")
    doc.add_paragraph("B.Tech Computer Science, NIT Surathkal 2021")
    doc.add_paragraph("Projects")
    doc.add_paragraph("Payments Gateway API using FastAPI and PostgreSQL")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_upload_rejects_invalid_format(client: TestClient) -> None:
    _, auth = register_and_auth(client)
    resp = client.post(
        "/api/v1/resume/upload",
        headers={"Authorization": auth},
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert resp.status_code == 400


def test_upload_rejects_spoofed_pdf(client: TestClient) -> None:
    _, auth = register_and_auth(client)
    resp = client.post(
        "/api/v1/resume/upload",
        headers={"Authorization": auth},
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert resp.status_code == 400


def test_upload_docx_extracts_and_updates_profile(client: TestClient) -> None:
    _, auth = register_and_auth(client)
    docx_bytes = _make_sample_docx()
    resp = client.post(
        "/api/v1/resume/upload",
        headers={"Authorization": auth},
        files={
            "file": (
                "ananya_resume.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    parsed = body["parsed_content"]
    assert "Python" in parsed["skills"]["technical"]
    assert "FastAPI" in parsed["skills"]["technical"]
    assert parsed["current_city"] == "Bengaluru"
    assert parsed["total_experience_years"] == 3.0

    profile = client.get("/api/v1/resume/profile", headers={"Authorization": auth})
    assert profile.status_code == 200
    assert "PostgreSQL" in profile.json()["skills"]["technical"]


def test_delete_resume_and_user_isolation(client: TestClient) -> None:
    _, auth_a = register_and_auth(client, name="Owner A", email="ownera@example.com")
    _, auth_b = register_and_auth(client, name="Other B", email="otherb@example.com")
    docx_bytes = _make_sample_docx()
    mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    r1 = client.post("/api/v1/resume/upload", headers={"Authorization": auth_a}, files={"file": ("r1.docx", docx_bytes, mime)})
    r2 = client.post("/api/v1/resume/upload", headers={"Authorization": auth_a}, files={"file": ("r2.docx", docx_bytes, mime)})
    assert r1.status_code == 201 and r2.status_code == 201
    id1, id2 = r1.json()["id"], r2.json()["id"]

    # Another user MUST NOT delete Owner A's resume
    assert client.delete(f"/api/v1/resume/{id2}", headers={"Authorization": auth_b}).status_code == 404

    # Deleting primary resume promotes the remaining resume to primary
    del_resp = client.delete(f"/api/v1/resume/{id2}", headers={"Authorization": auth_a})
    assert del_resp.status_code == 200
    remaining = client.get("/api/v1/resume/list", headers={"Authorization": auth_a}).json()
    assert len(remaining) == 1
    assert remaining[0]["id"] == id1
    assert remaining[0]["is_primary"] is True


def test_resume_maker_all_five_templates_pdf_and_docx(client: TestClient) -> None:
    _, auth = register_and_auth(client, name="Maker User", email="maker@example.com")
    tpls = client.get("/api/v1/resume/templates")
    assert tpls.status_code == 200
    template_list = tpls.json()["templates"]
    assert len(template_list) == 5

    sample_data = {
        "full_name": "Kiran Rao",
        "email": "kiran@example.com",
        "phone": "+91 90000 11111",
        "current_city": "Hyderabad",
        "summary": "Full-stack engineer focused on Python APIs and modern web applications.",
        "skills": {"technical": ["Python", "FastAPI", "PostgreSQL", "Docker"], "soft": ["Teamwork"]},
        "experience": [{"title": "Software Engineer", "company": "Acme Corp", "start_date": "2023", "end_date": "Present", "description": "Built REST APIs."}],
        "projects": [{"name": "ApplyPilot", "technologies": ["Python", "JS"], "description": "Job automation tool."}],
        "education": [{"degree": "B.Tech CSE", "institution": "JNTU", "end_year": "2023", "grade": "8.6 CGPA"}],
        "certifications": ["AWS Cloud Practitioner"],
        "achievements": ["Hackathon Finalist"],
    }

    for tpl in template_list:
        tid = tpl["id"]
        pdf = client.post(
            "/api/v1/resume/build",
            headers={"Authorization": auth},
            json={"template": tid, "format": "pdf", "resume_data": sample_data},
        )
        assert pdf.status_code == 200, f"PDF failed for {tid}: {pdf.text}"
        assert pdf.content.startswith(b"%PDF")

        docx = client.post(
            "/api/v1/resume/build",
            headers={"Authorization": auth},
            json={"template": tid, "format": "docx", "resume_data": sample_data},
        )
        assert docx.status_code == 200, f"DOCX failed for {tid}: {docx.text}"
        assert docx.content.startswith(b"PK\x03\x04")


def test_resume_analyze_ats_and_best_roles(client: TestClient) -> None:
    _, auth = register_and_auth(client, name="ATS User", email="ats@example.com")

    strong_resume = {
        "full_name": "Ananya Iyer",
        "email": "ananya@example.com",
        "phone": "+91 98765 00001",
        "current_city": "Bengaluru",
        "summary": "Backend engineer with 3 years building scalable Python APIs and PostgreSQL services.",
        "skills": {
            "technical": ["Python", "SQL", "FastAPI", "PostgreSQL", "Docker", "Redis", "REST API", "Git"],
            "soft": ["Communication", "Problem Solving"],
        },
        "experience": [
            {
                "title": "Python Backend Developer",
                "company": "FinTech Labs",
                "start_date": "2023",
                "end_date": "Present",
                "description": "Built FastAPI microservices reducing API latency by 35% for 50000 users.",
            }
        ],
        "projects": [
            {"name": "TaskQueue", "technologies": ["Python", "Redis"], "description": "Automated batch jobs."}
        ],
        "education": [{"degree": "B.Tech CSE", "institution": "NIT Trichy", "end_year": "2022", "grade": "8.9 CGPA"}],
        "certifications": ["AWS Cloud Practitioner"],
        "achievements": ["Winner, HackIndia 2022"],
    }

    classic = client.post(
        "/api/v1/resume/analyze",
        headers={"Authorization": auth},
        json={
            "template": "classic_ats",
            "resume_data": strong_resume,
            "target_job_title": "Python Backend Developer",
            "job_description": "Looking for Python, FastAPI, PostgreSQL, Docker, and Kubernetes experience.",
        },
    )
    assert classic.status_code == 200, classic.text
    c_body = classic.json()
    assert c_body["ats_score"] >= 80
    assert c_body["template_ats_score"] == 10
    assert c_body["best_roles"][0]["title"] == "Python Backend Developer"
    assert "kubernetes" in c_body["missing_keywords"]
    assert "python" in c_body["matched_keywords"]

    two_col = client.post(
        "/api/v1/resume/analyze",
        headers={"Authorization": auth},
        json={"template": "two_column_pro", "resume_data": strong_resume},
    )
    assert two_col.status_code == 200
    assert two_col.json()["template_ats_score"] == 7
    assert two_col.json()["template_ats_score"] < c_body["template_ats_score"]

    # Sparse resume must score low and provide actionable tips
    sparse = client.post(
        "/api/v1/resume/analyze",
        headers={"Authorization": auth},
        json={"template": "classic_ats", "resume_data": {"full_name": "New User"}},
    )
    assert sparse.status_code == 200
    s_body = sparse.json()
    assert s_body["ats_score"] < 40
    assert len(s_body["tips"]) >= 3
