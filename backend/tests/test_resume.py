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
