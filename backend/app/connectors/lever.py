"""Official Lever ATS Postings API + credentialed application submission connector."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

import httpx

from app.connectors.base import (
    ConnectorSearchParams,
    ConnectorSearchResult,
    ConnectorSubmissionPayload,
    ConnectorSubmissionResult,
    DiscoveredJob,
    JobPlatformConnector,
    location_matches,
)
from app.core.config import get_settings
from app.core.logging import get_logger, safe_error_summary

logger = get_logger(__name__)


class LeverConnector(JobPlatformConnector):
    platform = "lever"
    display_name = "Lever ATS"
    category = "ats"
    supports_discovery = True
    supports_api_apply = True
    automation_policy = (
        "Uses Lever's official public Postings API for job discovery and the authorized "
        "Lever Postings submission endpoint when LEVER_API_KEY is configured."
    )
    setup_instructions = (
        "Set LEVER_DEFAULT_COMPANIES (comma-separated Lever site slugs) for discovery. "
        "Set LEVER_API_KEY from Lever Settings > Integrations & API > Postings API for authorized apply."
    )

    def __init__(self, api_key: Optional[str] = None, default_companies: Optional[list[str]] = None) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.lever_api_key
        self.default_companies = default_companies if default_companies is not None else settings.lever_companies

    def credentials_configured(self) -> bool:
        return bool(self.api_key)

    def search_jobs(self, params: ConnectorSearchParams) -> ConnectorSearchResult:
        companies = params.extra.get("lever_companies") or self.default_companies
        if not companies:
            return ConnectorSearchResult(
                source=self.platform,
                status="skipped",
                message=(
                    "No Lever company slugs configured. Add company slugs in Search or "
                    "LEVER_DEFAULT_COMPANIES."
                ),
            )

        query_lower = (params.query or "").lower().strip()
        loc_lower = (params.location or "").lower().strip()
        discovered: list[DiscoveredJob] = []
        errors: list[str] = []

        with httpx.Client(timeout=15.0) as client:
            for company in companies:
                slug = company.strip().lower()
                if not slug:
                    continue
                url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
                try:
                    resp = client.get(url)
                    if resp.status_code == 404:
                        errors.append(f"Company '{slug}' not found (404)")
                        continue
                    resp.raise_for_status()
                    postings = resp.json()
                except Exception as exc:
                    logger.warning("Lever '%s' fetch failed: %s", slug, safe_error_summary(exc))
                    errors.append(f"Company '{slug}' unavailable")
                    continue

                for item in postings if isinstance(postings, list) else []:
                    title = item.get("text") or ""
                    categories = item.get("categories") or {}
                    loc_name = categories.get("location") or "Unknown"
                    commitment = categories.get("commitment")
                    desc = item.get("descriptionPlain") or item.get("description") or ""
                    lists_text = "\n".join(
                        f"{lst.get('text', '')}: {lst.get('content', '')}" for lst in item.get("lists", [])
                    )
                    full_desc = f"{desc}\n{lists_text}".strip()

                    if query_lower and query_lower not in title.lower() and query_lower not in full_desc.lower():
                        continue
                    if loc_lower and not location_matches(loc_lower, loc_name):
                        continue

                    posted_at = None
                    if item.get("createdAt"):
                        try:
                            posted_at = datetime.fromtimestamp(item["createdAt"] / 1000.0, tz=timezone.utc)
                        except (TypeError, ValueError, OSError):
                            posted_at = None

                    work_mode = (item.get("workplaceType") or "").lower() or (
                        "remote" if "remote" in loc_name.lower() else "onsite"
                    )
                    discovered.append(
                        DiscoveredJob(
                            external_id=f"{slug}:{item.get('id')}",
                            title=title,
                            company=slug.replace("-", " ").title(),
                            location=loc_name,
                            description=full_desc,
                            source=self.platform,
                            job_url=item.get("hostedUrl") or "",
                            apply_url=item.get("applyUrl") or item.get("hostedUrl") or "",
                            employment_type=commitment,
                            work_mode=work_mode,
                            supports_api_apply=bool(self.api_key),
                            posted_at=posted_at,
                            raw_metadata={"company_slug": slug, "posting_id": item.get("id")},
                        )
                    )

        msg = f"Fetched {len(discovered)} job(s) from {len(companies)} Lever company board(s)."
        if errors:
            msg += " Warnings: " + "; ".join(errors)
        return ConnectorSearchResult(
            source=self.platform,
            status="ok" if discovered or not errors else "error",
            jobs=discovered,
            message=msg,
        )

    def submit_application(self, payload: ConnectorSubmissionPayload) -> ConnectorSubmissionResult:
        if not self.api_key:
            return ConnectorSubmissionResult(
                submitted=False,
                channel="manual_fallback",
                manual_apply_url=payload.apply_url or payload.job_url,
                message=(
                    "LEVER_API_KEY is not configured. Open the Lever application URL "
                    "to complete submission with your prepared resume and cover letter."
                ),
            )

        company_slug = payload.metadata.get("company_slug")
        posting_id = payload.metadata.get("posting_id")
        if not company_slug and payload.job_external_id and ":" in payload.job_external_id:
            company_slug, posting_id = payload.job_external_id.split(":", 1)
        if not company_slug or not posting_id:
            return ConnectorSubmissionResult(
                submitted=False,
                channel="manual_fallback",
                manual_apply_url=payload.apply_url or payload.job_url,
                error="Missing Lever company_slug/posting_id metadata.",
                message="Could not determine Lever API endpoint. Complete manually.",
            )

        url = f"https://api.lever.co/v0/postings/{company_slug}/{posting_id}?key={self.api_key}"
        form_data = {
            "name": payload.full_name,
            "email": payload.email,
            "phone": payload.phone or "",
            "comments": payload.cover_letter_text,
        }
        files = {
            "resume": (
                payload.resume_filename,
                payload.resume_bytes,
                "application/pdf" if payload.resume_filename.endswith(".pdf") else "application/octet-stream",
            )
        }
        try:
            with httpx.Client(timeout=25.0) as client:
                resp = client.post(url, data=form_data, files=files)
            if resp.status_code in (200, 201):
                body = resp.json() if resp.content else {}
                ref = str(body.get("applicationId") or f"lever-{company_slug}-{posting_id}")
                return ConnectorSubmissionResult(
                    submitted=True,
                    channel="lever_api",
                    reference=ref,
                    message="Application submitted via official Lever Postings API.",
                )
            return ConnectorSubmissionResult(
                submitted=False,
                channel="lever_api",
                manual_apply_url=payload.apply_url or payload.job_url,
                error=f"Lever API returned HTTP {resp.status_code}",
                message=(
                    f"Lever API rejected submission (HTTP {resp.status_code}). "
                    "Verify your API key permissions or complete manually."
                ),
            )
        except Exception as exc:
            logger.error("Lever submission failed: %s", safe_error_summary(exc))
            return ConnectorSubmissionResult(
                submitted=False,
                channel="lever_api",
                manual_apply_url=payload.apply_url or payload.job_url,
                error=safe_error_summary(exc)["message"],
                message="Lever API submission failed due to a network or API error.",
            )
