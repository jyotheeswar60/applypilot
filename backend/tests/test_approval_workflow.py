"""Critical safety tests: mandatory approval, hash-based invalidation, submission blocking, and user isolation."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agents.application_submission import ApplicationSubmissionAgent, SubmissionBlockedError
from app.connectors.base import ConnectorSubmissionResult, JobPlatformConnector
from app.models.application import Application, ApplicationStatus
from tests.conftest import register_and_auth


class _MockSubmitConnector(JobPlatformConnector):
    platform = "greenhouse"
    display_name = "Mock Greenhouse"
    supports_discovery = True
    supports_api_apply = True

    def credentials_configured(self) -> bool:
        return True

    def search_jobs(self, params):
        raise NotImplementedError

    def submit_application(self, payload):
        return ConnectorSubmissionResult(
            submitted=True,
            channel="mock_greenhouse_api",
            reference="REF-12345",
            message="Mock submitted successfully.",
        )


def _import_sample_job(client: TestClient, auth: str, source: str = "greenhouse") -> str:
    resp = client.post(
        "/api/v1/jobs/import",
        headers={"Authorization": auth},
        json={
            "title": "Python Engineer",
            "company": "Razorpay Test",
            "location": "Bengaluru",
            "description": "Python, FastAPI, SQL, Redis backend engineering role in Bengaluru.",
            "source": source,
            "job_url": f"https://example.com/{source}/job-1",
            "work_mode": "hybrid",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["job"]["id"]


def test_submission_blocked_without_approval(client: TestClient) -> None:
    _, auth = register_and_auth(client)
    job_id = _import_sample_job(client, auth)
    prep = client.post("/api/v1/applications/prepare", headers={"Authorization": auth}, json={"job_id": job_id})
    assert prep.status_code == 201
    app_id = prep.json()["id"]

    # Attempt to submit WITHOUT approving
    submit_resp = client.post(f"/api/v1/applications/{app_id}/submit", headers={"Authorization": auth})
    assert submit_resp.status_code == 409
    assert "approval" in submit_resp.json()["detail"].lower()


def test_edit_after_approval_invalidates_approval(client: TestClient) -> None:
    _, auth = register_and_auth(client)
    job_id = _import_sample_job(client, auth)
    prep = client.post("/api/v1/applications/prepare", headers={"Authorization": auth}, json={"job_id": job_id})
    app_data = prep.json()
    app_id = app_data["id"]

    # Approve WITHOUT auto_submit
    approve = client.post(
        f"/api/v1/applications/{app_id}/approve",
        headers={"Authorization": auth},
        json={"expected_content_hash": app_data["current_content_hash"], "auto_submit": False},
    )
    assert approve.status_code == 200
    assert approve.json()["status"] == ApplicationStatus.APPROVED

    # Modify cover letter -> MUST invalidate previous approval and revert status
    edit = client.put(
        f"/api/v1/applications/{app_id}",
        headers={"Authorization": auth},
        json={"cover_letter_text": "Edited cover letter text after approval."},
    )
    assert edit.status_code == 200
    assert edit.json()["status"] == ApplicationStatus.WAITING_FOR_APPROVAL
    assert edit.json()["latest_approval"]["invalidated"] is True

    # Submitting now MUST be blocked until re-approved
    blocked = client.post(f"/api/v1/applications/{app_id}/submit", headers={"Authorization": auth})
    assert blocked.status_code == 409


def test_authorized_mock_submission_and_duplicate_block(client: TestClient, db_session: Session) -> None:
    _, auth = register_and_auth(client)
    job_id = _import_sample_job(client, auth, source="greenhouse")
    prep = client.post("/api/v1/applications/prepare", headers={"Authorization": auth}, json={"job_id": job_id})
    app_id = prep.json()["id"]

    approve = client.post(
        f"/api/v1/applications/{app_id}/approve",
        headers={"Authorization": auth},
        json={"auto_submit": False},
    )
    assert approve.status_code == 200

    app_obj = db_session.query(Application).filter(Application.id == app_id).first()
    assert app_obj is not None
    agent = ApplicationSubmissionAgent(connectors={"greenhouse": _MockSubmitConnector()})
    result = agent.submit_approved(db_session, app_obj)
    assert result.submitted is True
    assert result.submission_reference == "REF-12345"

    # Duplicate submission blocked
    try:
        agent.submit_approved(db_session, app_obj)
        assert False, "Duplicate submission should have raised SubmissionBlockedError"
    except SubmissionBlockedError:
        pass


def test_manual_fallback_for_restricted_platform(client: TestClient) -> None:
    _, auth = register_and_auth(client)
    job_id = _import_sample_job(client, auth, source="linkedin")
    prep = client.post("/api/v1/applications/prepare", headers={"Authorization": auth}, json={"job_id": job_id})
    app_id = prep.json()["id"]

    res = client.post(
        f"/api/v1/applications/{app_id}/approve",
        headers={"Authorization": auth},
        json={"auto_submit": True},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["submitted"] is False
    assert body["status"] == ApplicationStatus.MANUAL_ACTION_REQUIRED
    assert body["manual_apply_url"] == "https://example.com/linkedin/job-1"


def test_user_data_isolation(client: TestClient) -> None:
    _, auth_a = register_and_auth(client, name="User A", email="usera@example.com")
    _, auth_b = register_and_auth(client, name="User B", email="userb@example.com")

    job_id = _import_sample_job(client, auth_a)
    prep = client.post("/api/v1/applications/prepare", headers={"Authorization": auth_a}, json={"job_id": job_id})
    app_id = prep.json()["id"]

    # User B must NOT be able to view, edit, approve, or reject User A's application
    assert client.get(f"/api/v1/applications/{app_id}", headers={"Authorization": auth_b}).status_code == 404
    assert client.put(f"/api/v1/applications/{app_id}", headers={"Authorization": auth_b}, json={"cover_letter_text": "hack"}).status_code == 404
    assert client.post(f"/api/v1/applications/{app_id}/approve", headers={"Authorization": auth_b}, json={}).status_code == 404
    assert client.get("/api/v1/applications/pending", headers={"Authorization": auth_b}).json() == []


def test_batch_prepare_by_location_approve_and_summary(client: TestClient) -> None:
    _, auth = register_and_auth(client, name="Batch User", email="batch@example.com")

    # Import 2 jobs in Bengaluru/Bangalore and 1 in Mumbai
    for title, loc, url in [
        ("Backend Engineer 1", "Bengaluru", "https://example.com/linkedin/blr-1"),
        ("Backend Engineer 2", "Bangalore", "https://example.com/naukri/blr-2"),
        ("Frontend Engineer", "Mumbai", "https://example.com/linkedin/bom-1"),
    ]:
        r = client.post(
            "/api/v1/jobs/import",
            headers={"Authorization": auth},
            json={
                "title": title,
                "company": "India Tech",
                "location": loc,
                "description": "Python FastAPI SQL role.",
                "source": "linkedin",
                "job_url": url,
            },
        )
        assert r.status_code == 201, r.text

    # Batch prepare for Bengaluru MUST match BOTH "Bengaluru" and "Bangalore" (not Mumbai)
    prep = client.post(
        "/api/v1/applications/prepare-batch",
        headers={"Authorization": auth},
        json={"location": "Bengaluru", "min_score": 0},
    )
    assert prep.status_code == 201, prep.text
    prep_body = prep.json()
    assert prep_body["total_matching_jobs"] == 2
    assert prep_body["prepared_count"] == 2

    # Batch approve all pending
    app_batch = client.post(
        "/api/v1/applications/approve-batch",
        headers={"Authorization": auth},
        json={"approve_all_pending": True},
    )
    assert app_batch.status_code == 200, app_batch.text
    ab = app_batch.json()
    assert ab["total_requested"] == 2
    # LinkedIn has no authorized auto-submit API, so both honestly fall back to manual_action_required
    assert ab["manual_action_count"] == 2
    assert ab["submitted_count"] == 0

    # Summary reports exact counts
    summary = client.get("/api/v1/applications/summary", headers={"Authorization": auth})
    assert summary.status_code == 200, summary.text
    s = summary.json()
    assert s["total_applications"] == 2
    assert s["manual_action_count"] == 2
    assert s["waiting_for_approval_count"] == 0
    assert s["submitted_count"] == 0


def test_personal_email_settings_and_recruiter_send(client: TestClient, monkeypatch) -> None:
    _, auth = register_and_auth(client, name="Mail User", email="mailuser@example.com")

    # Configure personal SMTP (password must NEVER be echoed back)
    put_em = client.put(
        "/api/v1/settings/email",
        headers={"Authorization": auth},
        json={
            "smtp_host": "smtp.gmail.com",
            "smtp_port": 587,
            "smtp_user": "mailuser@gmail.com",
            "password": "super-secret-app-password",
            "use_tls": True,
        },
    )
    assert put_em.status_code == 200, put_em.text
    assert put_em.json()["configured"] is True
    assert put_em.json()["source"] == "user"
    assert put_em.json()["has_password"] is True
    assert "super-secret-app-password" not in put_em.text

    job_id = _import_sample_job(client, auth, source="linkedin")
    prep = client.post("/api/v1/applications/prepare", headers={"Authorization": auth}, json={"job_id": job_id})
    app_id = prep.json()["id"]

    # Blocked without explicit confirmation
    blocked = client.post(
        f"/api/v1/applications/{app_id}/send-email",
        headers={"Authorization": auth},
        json={
            "to_email": "hr@company.com",
            "subject": "Application for Python Engineer",
            "body": "Hello team, please find my resume attached.",
            "confirm_send": False,
        },
    )
    assert blocked.status_code == 400

    # Mock actual SMTP transport to avoid real email sending during tests
    captured = {}

    def _fake_send(**kwargs):
        captured.update(kwargs)
        return True, None

    monkeypatch.setattr("app.api.routes.applications.send_email_detailed", _fake_send)

    sent = client.post(
        f"/api/v1/applications/{app_id}/send-email",
        headers={"Authorization": auth},
        json={
            "to_email": "hr@company.com",
            "subject": "Application for Python Engineer",
            "body": "Hello team, please find my tailored resume and cover letter attached.",
            "attach_resume": True,
            "attach_cover_letter": True,
            "confirm_send": True,
        },
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["sent"] is True
    assert sent.json()["status"] == ApplicationStatus.SUBMITTED
    assert captured["to_email"] == "hr@company.com"
    assert len(captured["attachments"]) == 2
    assert captured["attachments"][0][0].endswith("_Resume.pdf")
    assert captured["attachments"][1][0].endswith("_Cover_Letter.pdf")

    # Disconnect email cleanly
    disc = client.delete("/api/v1/settings/email", headers={"Authorization": auth})
    assert disc.status_code == 200
    assert client.get("/api/v1/settings/email", headers={"Authorization": auth}).json()["configured"] is False


def test_autopilot_pipeline_respects_approval_flag(client: TestClient, monkeypatch) -> None:
    _, auth = register_and_auth(client, name="Auto User", email="auto@example.com")
    _import_sample_job(client, auth, source="linkedin")

    # Prevent external network requests during test
    monkeypatch.setattr(
        "app.agents.job_discovery.JobDiscoveryAgent.search_and_store",
        lambda self, db, req: ([], 0, 0, []),
    )

    # Without auto_apply_approved -> prepares and leaves waiting_for_approval
    safe_run = client.post(
        "/api/v1/applications/autopilot",
        headers={"Authorization": auth},
        json={"query": "Python", "location": "Bengaluru", "min_score": 0, "auto_apply_approved": False},
    )
    assert safe_run.status_code == 200, safe_run.text
    b1 = safe_run.json()
    assert b1["jobs_matched"] == 1
    assert b1["waiting_approval_count"] == 1
    assert b1["submitted_count"] == 0

    # With explicit auto_apply_approved=True -> moves LinkedIn role honestly to manual_action_required
    auth_run = client.post(
        "/api/v1/applications/autopilot",
        headers={"Authorization": auth},
        json={"query": "Python", "location": "Bengaluru", "min_score": 0, "auto_apply_approved": True},
    )
    assert auth_run.status_code == 200, auth_run.text
    b2 = auth_run.json()
    assert b2["manual_ready_count"] == 1
    assert b2["submitted_count"] == 0
