"""Connector registry and lookup helpers."""

from __future__ import annotations

from app.connectors.base import JobPlatformConnector
from app.connectors.company_career import CompanyCareerConnector
from app.connectors.greenhouse import GreenhouseConnector
from app.connectors.lever import LeverConnector
from app.connectors.platforms import (
    IndeedConnector,
    InternshalaConnector,
    LinkedInConnector,
    NaukriConnector,
    WellfoundConnector,
)


def get_all_connectors() -> dict[str, JobPlatformConnector]:
    connectors: list[JobPlatformConnector] = [
        GreenhouseConnector(),
        LeverConnector(),
        CompanyCareerConnector(),
        LinkedInConnector(),
        NaukriConnector(),
        IndeedConnector(),
        WellfoundConnector(),
        InternshalaConnector(),
    ]
    return {c.platform: c for c in connectors}


def get_connector(platform: str) -> JobPlatformConnector | None:
    return get_all_connectors().get((platform or "").lower().strip())


def list_connector_statuses() -> list[dict]:
    return [connector.get_status() for connector in get_all_connectors().values()]
