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
        "company_career",
        "linkedin",
        "naukri",
        "indeed",
        "wellfound",
        "internshala",
    }.issubset(platforms)
