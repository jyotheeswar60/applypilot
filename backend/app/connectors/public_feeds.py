"""Permitted, free, zero-key official public job board API connectors.

- Remotive Public API: https://remotive.com/api/remote-jobs
- Arbeitnow Public API: https://www.arbeitnow.com/api/job-board-api

Both APIs are officially public for discovery with attribution and link directly
to the employer's application page (manual submit). No scraping or auth bypass.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from bs4 import BeautifulSoup
import httpx

from app.connectors.base import (
    ConnectorSearchParams,
    ConnectorSearchResult,
    DiscoveredJob,
    JobPlatformConnector,
    location_matches,
)
from app.core.logging import get_logger, safe_error_summary

logger = get_logger(__name__)


def _strip_html(html: str) -> str:
    if not html:
        return ""
    return " ".join(BeautifulSoup(html, "html.parser").get_text(" ").split())


class RemotiveConnector(JobPlatformConnector):
    platform = "remotive"
    display_name = "Remotive (Public API)"
    category = "job_board"
    supports_discovery = True
    supports_api_apply = False
    automation_policy = (
        "Uses Remotive's official free public remote-jobs JSON API for discovery. "
        "Applications open directly on the employer's original link (manual submission)."
    )
    setup_instructions = (
        "No API key required! Enable this connector to automatically discover live remote tech roles."
    )

    def credentials_configured(self) -> bool:
        return True

    def search_jobs(self, params: ConnectorSearchParams) -> ConnectorSearchResult:
        query = (params.query or "").strip()
        loc = (params.location or "").strip()
        url = "https://remotive.com/api/remote-jobs"
        query_params = {"limit": 50}
        if query:
            query_params["search"] = query

        discovered: list[DiscoveredJob] = []
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(url, params=query_params)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.warning("Remotive public API fetch failed: %s", safe_error_summary(exc))
            return ConnectorSearchResult(
                source=self.platform,
                status="error",
                message="Remotive public API is currently unreachable. Try again shortly.",
                discovery_url="https://remotive.com/remote-jobs",
            )

        for item in data.get("jobs", []):
            title = item.get("title") or ""
            cand_loc = item.get("candidate_required_location") or "Remote / Worldwide"
            # Include worldwide/remote/India-friendly roles when filtering by Indian cities
            loc_ok = (
                not loc
                or location_matches(loc, cand_loc)
                or "worldwide" in cand_loc.lower()
                or "anywhere" in cand_loc.lower()
                or "apac" in cand_loc.lower()
            )
            if not loc_ok:
                continue

            posted_at: Optional[datetime] = None
            if item.get("publication_date"):
                try:
                    posted_at = datetime.fromisoformat(str(item["publication_date"]).replace("Z", "+00:00"))
                    if posted_at.tzinfo is None:
                        posted_at = posted_at.replace(tzinfo=timezone.utc)
                except ValueError:
                    posted_at = None

            tags = [str(t) for t in (item.get("tags") or []) if t][:15]
            job_url = str(item.get("url") or "")
            if not job_url:
                continue

            discovered.append(
                DiscoveredJob(
                    external_id=str(item.get("id") or ""),
                    title=title,
                    company=str(item.get("company_name") or "Remote Employer"),
                    location=cand_loc,
                    description=_strip_html(item.get("description") or ""),
                    source=self.platform,
                    job_url=job_url,
                    apply_url=job_url,
                    salary=str(item["salary"]) if item.get("salary") else None,
                    employment_type=str(item.get("job_type") or "full-time").replace("_", "-"),
                    work_mode="remote",
                    required_skills=tags,
                    supports_api_apply=False,
                    posted_at=posted_at,
                )
            )

        return ConnectorSearchResult(
            source=self.platform,
            status="ok",
            jobs=discovered,
            message=f"Fetched {len(discovered)} live remote job(s) from Remotive public API.",
            discovery_url="https://remotive.com/remote-jobs",
        )


class ArbeitnowConnector(JobPlatformConnector):
    platform = "arbeitnow"
    display_name = "Arbeitnow (Public API)"
    category = "job_board"
    supports_discovery = True
    supports_api_apply = False
    automation_policy = (
        "Uses Arbeitnow's official free public job-board JSON API for discovery. "
        "Applications open directly on the employer's portal (manual submission)."
    )
    setup_instructions = (
        "No API key required! Enable this connector to automatically discover live tech & remote roles."
    )

    def credentials_configured(self) -> bool:
        return True

    def search_jobs(self, params: ConnectorSearchParams) -> ConnectorSearchResult:
        query_lower = (params.query or "").strip().lower()
        loc = (params.location or "").strip()
        url = "https://www.arbeitnow.com/api/job-board-api"

        discovered: list[DiscoveredJob] = []
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(url)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.warning("Arbeitnow public API fetch failed: %s", safe_error_summary(exc))
            return ConnectorSearchResult(
                source=self.platform,
                status="error",
                message="Arbeitnow public API is currently unreachable. Try again shortly.",
                discovery_url="https://www.arbeitnow.com/",
            )

        for item in data.get("data", []):
            title = str(item.get("title") or "")
            desc = _strip_html(str(item.get("description") or ""))
            loc_name = str(item.get("location") or ("Remote" if item.get("remote") else "Global"))
            if item.get("remote") and "remote" not in loc_name.lower():
                loc_name = f"{loc_name} (Remote)"

            if query_lower and query_lower not in title.lower() and query_lower not in desc.lower():
                continue
            if loc and not (item.get("remote") or location_matches(loc, loc_name)):
                continue

            posted_at: Optional[datetime] = None
            if item.get("created_at"):
                try:
                    posted_at = datetime.fromtimestamp(int(item["created_at"]), tz=timezone.utc)
                except (TypeError, ValueError, OSError):
                    posted_at = None

            job_url = str(item.get("url") or "")
            if not job_url:
                continue

            discovered.append(
                DiscoveredJob(
                    external_id=str(item.get("slug") or ""),
                    title=title,
                    company=str(item.get("company_name") or "Employer"),
                    location=loc_name,
                    description=desc,
                    source=self.platform,
                    job_url=job_url,
                    apply_url=job_url,
                    work_mode="remote" if item.get("remote") else "onsite",
                    required_skills=[str(t) for t in (item.get("tags") or []) if t][:15],
                    supports_api_apply=False,
                    posted_at=posted_at,
                )
            )

        return ConnectorSearchResult(
            source=self.platform,
            status="ok",
            jobs=discovered,
            message=f"Fetched {len(discovered)} live job(s) from Arbeitnow public API.",
            discovery_url="https://www.arbeitnow.com/",
        )
