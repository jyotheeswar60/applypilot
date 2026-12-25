"""Tests for platform connector honesty, SSRF guard, and error handling."""

from __future__ import annotations

from app.connectors.base import ConnectorSearchParams
from app.connectors.company_career import _is_safe_public_url
from app.connectors.platforms import (
    IndeedConnector,
    InternshalaConnector,
    LinkedInConnector,
    NaukriConnector,
    WellfoundConnector,
)
from app.connectors.registry import list_connector_statuses


def test_ssrf_blocks_private_and_loopback_urls() -> None:
    assert _is_safe_public_url("http://127.0.0.1:8000/secret") is False
    assert _is_safe_public_url("http://localhost/admin") is False
    assert _is_safe_public_url("http://169.254.169.254/latest/meta-data/") is False
    assert _is_safe_public_url("file:///etc/passwd") is False


def test_restricted_platforms_return_manual_discovery_urls() -> None:
    params = ConnectorSearchParams(query="Python Developer", location="Bengaluru")
    for cls in (LinkedInConnector, NaukriConnector, IndeedConnector, WellfoundConnector, InternshalaConnector):
        res = cls().search_jobs(params)
        assert res.status in {"manual_only", "requires_credentials"}
        assert res.jobs == []
        assert res.discovery_url and res.discovery_url.startswith("https://")


def test_connector_registry_exposes_all_platforms() -> None:
    platforms = {item["platform"] for item in list_connector_statuses()}
    assert {
        "greenhouse",
        "lever",
        "remotive",
        "arbeitnow",
        "company_career",
        "linkedin",
        "naukri",
        "indeed",
        "wellfound",
        "internshala",
    }.issubset(platforms)


def test_per_user_connector_configure_and_disconnect(client) -> None:
    from tests.conftest import register_and_auth

    _, auth = register_and_auth(client, name="Conn User", email="conn@example.com")

    # Configure Greenhouse boards + encrypted API key
    put_resp = client.put(
        "/api/v1/settings/connectors/greenhouse",
        headers={"Authorization": auth},
        json={
            "is_enabled": True,
            "boards": ["razorpay", "postman"],
            "api_key": "gh-secret-test-key",
        },
    )
    assert put_resp.status_code == 200, put_resp.text
    body = put_resp.json()
    assert body["platform"] == "greenhouse"
    assert body["credentials_configured"] is True
    assert body["status"] == "connected"
    assert body["saved_config"]["boards"] == ["razorpay", "postman"]
    # Secret must NEVER be leaked in API response
    assert "gh-secret-test-key" not in put_resp.text

    # Confirm GET reflects per-user connection
    get_resp = client.get("/api/v1/settings/connectors", headers={"Authorization": auth})
    assert get_resp.status_code == 200
    gh = next(item for item in get_resp.json() if item["platform"] == "greenhouse")
    assert gh["credentials_configured"] is True
    assert "gh-secret-test-key" not in get_resp.text

    # Disconnect removes saved credential
    del_resp = client.delete("/api/v1/settings/connectors/greenhouse", headers={"Authorization": auth})
    assert del_resp.status_code == 200
    after = client.get("/api/v1/settings/connectors", headers={"Authorization": auth})
    gh_after = next(item for item in after.json() if item["platform"] == "greenhouse")
    assert gh_after["saved_config"] == {}
    assert gh_after["credentials_configured"] is False


def test_static_html_css_js_frontend_served(client) -> None:
    for path in ("/", "/index.html"):
        index = client.get(path)
        assert index.status_code == 200
        assert "ApplyPilot" in index.text
        assert "./app.js" in index.text
        assert "./styles.css" in index.text

    for css_path in ("/styles.css", "/static/styles.css"):
        css = client.get(css_path)
        assert css.status_code == 200
        assert "--brand" in css.text

    for js_path in ("/app.js", "/static/app.js"):
        js = client.get(js_path)
        assert js.status_code == 200
        assert "/api/v1" in js.text


def test_walkins_monthly_filter_and_daily_check(client, monkeypatch) -> None:
    from app.core.config import get_settings
    from tests.conftest import register_and_auth

    _, auth = register_and_auth(client, name="Walkin User", email="walkin@example.com")

    # Add a walk-in drive in Bengaluru
    add_blr = client.post(
        "/api/v1/jobs/walk-ins/add",
        headers={"Authorization": auth},
        json={
            "title": "Software Engineer Walk-In Drive",
            "company": "Tech India",
            "location": "Bengaluru",
            "venue": "Manyata Tech Park, Block B",
            "walkin_date": "2026-12-28",
            "walkin_time": "10:00 AM - 2:00 PM",
            "job_url": "https://example.com/walkin/blr-1",
            "description": "Direct in-person interview drive for Python developers.",
        },
    )
    assert add_blr.status_code == 201, add_blr.text

    # Add a walk-in drive in Mumbai
    add_bom = client.post(
        "/api/v1/jobs/walk-ins/add",
        headers={"Authorization": auth},
        json={
            "title": "QA Engineer Walk-In",
            "company": "FinCorp",
            "location": "Mumbai",
            "job_url": "https://example.com/walkin/bom-1",
        },
    )
    assert add_bom.status_code == 201

    # Filtering for Bangalore (alias of Bengaluru) over 30 days returns only Bengaluru drive
    wi_blr = client.get("/api/v1/jobs/walk-ins?location=Bangalore&days=30", headers={"Authorization": auth})
    assert wi_blr.status_code == 200, wi_blr.text
    body = wi_blr.json()
    assert body["total_walkins"] == 1
    assert body["walk_ins"][0]["venue"] == "Manyata Tech Park, Block B"
    assert isinstance(body["walk_ins"][0]["required_skills"], list)
    assert "python" in [s.lower() for s in body["walk_ins"][0]["required_skills"]]
    assert len(body["platform_links"]) == 4

    # Filtering by both job title (query) and location narrows results and updates platform links
    wi_title_hit = client.get(
        "/api/v1/jobs/walk-ins?location=Bengaluru&query=Software+Engineer&days=30",
        headers={"Authorization": auth},
    )
    assert wi_title_hit.status_code == 200
    hit_body = wi_title_hit.json()
    assert hit_body["query"] == "Software Engineer"
    assert hit_body["total_walkins"] == 1
    assert "Software+Engineer" in hit_body["platform_links"][0]["url"]
    assert "Software+Engineer" in hit_body["platform_links"][1]["url"]

    wi_title_miss = client.get(
        "/api/v1/jobs/walk-ins?location=Bengaluru&query=QA+Engineer&days=30",
        headers={"Authorization": auth},
    )
    assert wi_title_miss.status_code == 200
    assert wi_title_miss.json()["total_walkins"] == 0

    # Daily check endpoint works cleanly without hitting external network
    monkeypatch.setattr(
        "app.agents.job_discovery.JobDiscoveryAgent.search_and_store",
        lambda self, db, req: ([], 0, 0, []),
    )
    dc = client.post("/api/v1/jobs/daily-check", headers={"Authorization": auth})
    assert dc.status_code == 200
    assert "Daily check complete" in dc.json()["message"]

    # Cron endpoint requires valid X-Cron-Secret
    assert client.post("/api/v1/jobs/daily-check-all").status_code == 403
    monkeypatch.setattr(get_settings(), "cron_secret", "test-cron-123")
    cron_ok = client.post("/api/v1/jobs/daily-check-all", headers={"X-Cron-Secret": "test-cron-123"})
    assert cron_ok.status_code == 200
    assert cron_ok.json()["users_checked"] >= 1
