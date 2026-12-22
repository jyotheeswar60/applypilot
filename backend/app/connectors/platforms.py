"""Compliant manual-workflow & API-gated connectors for Indian job platforms.

LinkedIn, Naukri, Indeed, Wellfound, and Internshala restrict unauthorized scraping
and automated submissions in their Terms of Service. These connectors NEVER scrape,
bypass CAPTCHAs, or pretend to submit. Instead, they transparently report authorization
status and generate direct, permitted discovery URLs for user-directed workflows.
"""

from __future__ import annotations

from app.connectors.base import (
    ConnectorSearchParams,
    ConnectorSearchResult,
    JobPlatformConnector,
    encode_query,
)
from app.core.config import get_settings


class LinkedInConnector(JobPlatformConnector):
    platform = "linkedin"
    display_name = "LinkedIn"
    category = "job_board"
    supports_discovery = False
    supports_api_apply = False
    automation_policy = (
        "LinkedIn prohibits unauthorized scraping and automated job applications. "
        "Provides direct LinkedIn Jobs discovery links for manual review and application."
    )
    setup_instructions = (
        "Official LinkedIn Apply/Jobs APIs require approved LinkedIn Talent Solutions partner access. "
        "Set LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET only after approval."
    )

    def credentials_configured(self) -> bool:
        s = get_settings()
        return bool(s.linkedin_client_id and s.linkedin_client_secret)

    def search_jobs(self, params: ConnectorSearchParams) -> ConnectorSearchResult:
        q = encode_query(params.query or " ".join(params.skills[:3]))
        loc = encode_query(params.location or "India")
        url = f"https://www.linkedin.com/jobs/search/?keywords={q}&location={loc}"
        if not self.credentials_configured():
            return ConnectorSearchResult(
                source=self.platform,
                status="manual_only",
                discovery_url=url,
                message=(
                    "LinkedIn does not allow automated scraping or unapproved API access. "
                    "Use the generated discovery link to review roles manually and add any posting you want AI to tailor."
                ),
            )
        return ConnectorSearchResult(
            source=self.platform,
            status="requires_credentials",
            discovery_url=url,
            message=(
                "LinkedIn credentials are present, but partner Job Search API endpoints require "
                "organization-specific entitlement. Use the direct discovery URL."
            ),
        )


class NaukriConnector(JobPlatformConnector):
    platform = "naukri"
    display_name = "Naukri.com"
    category = "job_board"
    supports_discovery = False
    supports_api_apply = False
    automation_policy = (
        "Naukri restricts automated scraping and bot submissions. "
        "Provides direct Naukri search links for user-directed discovery and manual apply."
    )
    setup_instructions = (
        "Obtain licensed Info Edge / Naukri enterprise API access and set NAUKRI_API_KEY."
    )

    def credentials_configured(self) -> bool:
        return bool(get_settings().naukri_api_key)

    def search_jobs(self, params: ConnectorSearchParams) -> ConnectorSearchResult:
        slug_q = "-".join((params.query or "software-engineer").lower().split())
        slug_loc = "-".join((params.location or "india").lower().split())
        url = f"https://www.naukri.com/{slug_q}-jobs-in-{slug_loc}"
        return ConnectorSearchResult(
            source=self.platform,
            status="manual_only" if not self.credentials_configured() else "requires_credentials",
            discovery_url=url,
            message=(
                "Naukri requires an authorized enterprise license for API access and prohibits "
                "automated scraping. Use the discovery link to browse and apply manually."
            ),
        )


class IndeedConnector(JobPlatformConnector):
    platform = "indeed"
    display_name = "Indeed India"
    category = "job_board"
    supports_discovery = False
    supports_api_apply = False
    automation_policy = (
        "Respects Indeed Terms of Service. Uses official Indeed India discovery URLs unless "
        "partner API access is explicitly granted."
    )
    setup_instructions = (
        "Apply for Indeed Partner API access and configure INDEED_CLIENT_ID and INDEED_CLIENT_SECRET."
    )

    def credentials_configured(self) -> bool:
        s = get_settings()
        return bool(s.indeed_client_id and s.indeed_client_secret)

    def search_jobs(self, params: ConnectorSearchParams) -> ConnectorSearchResult:
        q = encode_query(params.query or " ".join(params.skills[:3]))
        loc = encode_query(params.location or "India")
        url = f"https://in.indeed.com/jobs?q={q}&l={loc}"
        return ConnectorSearchResult(
            source=self.platform,
            status="manual_only" if not self.credentials_configured() else "requires_credentials",
            discovery_url=url,
            message=(
                "Indeed India API access requires approved partner credentials. "
                "Open the direct Indeed search link to review roles manually."
            ),
        )


class WellfoundConnector(JobPlatformConnector):
    platform = "wellfound"
    display_name = "Wellfound"
    category = "job_board"
    supports_discovery = False
    supports_api_apply = False
    automation_policy = (
        "Wellfound does not provide a public automated application API. "
        "Provides direct discovery links for manual review."
    )
    setup_instructions = "No public API is available; use the direct discovery URL and manual workflow."

    def credentials_configured(self) -> bool:
        return False

    def search_jobs(self, params: ConnectorSearchParams) -> ConnectorSearchResult:
        role_slug = "-".join((params.query or "software-engineer").lower().split())
        loc_slug = "-".join((params.location or "india").lower().split())
        url = f"https://wellfound.com/role/l/{role_slug}/{loc_slug}"
        return ConnectorSearchResult(
            source=self.platform,
            status="manual_only",
            discovery_url=url,
            message="Wellfound requires manual browsing and submission. Use the discovery link.",
        )


class InternshalaConnector(JobPlatformConnector):
    platform = "internshala"
    display_name = "Internshala"
    category = "job_board"
    supports_discovery = False
    supports_api_apply = False
    automation_policy = (
        "Internshala restricts automated scraping and bot applications. "
        "Provides direct discovery URLs for internships and fresher jobs in India."
    )
    setup_instructions = "No public API is available; use the direct discovery URL and manual workflow."

    def credentials_configured(self) -> bool:
        return False

    def search_jobs(self, params: ConnectorSearchParams) -> ConnectorSearchResult:
        role_slug = "-".join((params.query or "python").lower().split())
        is_internship = (params.employment_type or "").lower() == "internship"
        section = "internships" if is_internship else "jobs"
        url = f"https://internshala.com/{section}/{role_slug}-{section}/"
        return ConnectorSearchResult(
            source=self.platform,
            status="manual_only",
            discovery_url=url,
            message="Internshala requires manual browsing and submission. Use the discovery link.",
        )
