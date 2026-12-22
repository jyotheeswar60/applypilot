"""Official Greenhouse ATS Job Board API + credentialed application submission connector."""

from __future__ import annotations

import base64
from datetime import datetime
from typing import Optional

from bs4 import BeautifulSoup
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


def _strip_html(html: str) -> str:
    if not html:
        return ""
    return " ".join(BeautifulSoup(html, "html.parser").get_text(" ").split())


class GreenhouseConnector(JobPlatformConnector):
    platform = "greenhouse"
    display_name = "Greenhouse ATS"
    category = "ats"
    supports_discovery = True
    supports_api_apply = True
    automation_policy = (
        "Uses Greenhouse's official public Job Board API for discovery and the authorized "
        "Job Board / Harvest API for application submissions when credentials are provided."
    )
    setup_instructions = (
        "Set GREENHOUSE_DEFAULT_BOARDS (comma-separated board tokens, e.g. 'razorpay,postman') "
        "for discovery. Set GREENHOUSE_API_KEY (Job Board API / Harvest key from Greenhouse Admin) "
        "to enable authorized submissions."
    )

    def __init__(self, api_key: Optional[str] = None, default_boards: Optional[list[str]] = None) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.greenhouse_api_key
        self.default_boards = default_boards if default_boards is not None else settings.greenhouse_boards

    def credentials_configured(self) -> bool:
        return bool(self.api_key)

    def search_jobs(self, params: ConnectorSearchParams) -> ConnectorSearchResult:
        boards = params.extra.get("greenhouse_boards") or self.default_boards
        if not boards:
            return ConnectorSearchResult(
                source=self.platform,
                status="skipped",
                message=(
                    "No Greenhouse board tokens configured. Add board tokens in Search or "
                    "GREENHOUSE_DEFAULT_BOARDS (e.g. 'razorpay', 'chargebee', 'postman')."
                ),
            )

        query_lower = (params.query or "").lower().strip()
        loc_lower = (params.location or "").lower().strip()
        discovered: list[DiscoveredJob] = []
        errors: list[str] = []

        with httpx.Client(timeout=15.0) as client:
            for board in boards:
                token = board.strip().lower()
                if not token:
                    continue
                url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
                try:
                    resp = client.get(url)
                    if resp.status_code == 404:
                        errors.append(f"Board '{token}' not found (404)")
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                except Exception as exc:
                    logger.warning("Greenhouse board '%s' fetch failed: %s", token, safe_error_summary(exc))
                    errors.append(f"Board '{token}' unavailable")
                    continue

                for item in data.get("jobs", []):
                    title = item.get("title") or ""
                    loc_name = (item.get("location") or {}).get("name") or "Unknown"
                    desc = _strip_html(item.get("content") or "")

                    if query_lower and query_lower not in title.lower() and query_lower not in desc.lower():
                        continue
                    if loc_lower and not location_matches(loc_lower, loc_name):
                        continue

                    updated_at = None
                    if item.get("updated_at"):
                        try:
                            updated_at = datetime.fromisoformat(item["updated_at"].replace("Z", "+00:00"))
                        except ValueError:
                            updated_at = None

                    work_mode = "remote" if "remote" in loc_name.lower() else "hybrid" if "hybrid" in loc_name.lower() else "onsite"
                    discovered.append(
                        DiscoveredJob(
                            external_id=f"{token}:{item.get('id')}",
                            title=title,
                            company=token.replace("-", " ").title(),
                            location=loc_name,
                            description=desc,
                            source=self.platform,
                            job_url=item.get("absolute_url") or "",
                            apply_url=item.get("absolute_url") or "",
                            work_mode=work_mode,
                            supports_api_apply=bool(self.api_key),
                            posted_at=updated_at,
                            raw_metadata={"board_token": token, "job_id": item.get("id")},
                        )
                    )

        msg = f"Fetched {len(discovered)} job(s) from {len(boards)} Greenhouse board(s)."
        if errors:
            msg += " Warnings: " + "; ".join(errors)
        return ConnectorSearchResult(
            source=self.platform,
            status="ok" if discovered or not errors else "error",
            jobs=discovered,
            message=msg,
        )

    def check_job_active(self, job_url: str, external_id: Optional[str] = None) -> bool:
        if not external_id or ":" not in external_id:
            return True
        board_token, job_id = external_id.split(":", 1)
        url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs/{job_id}"
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(url)
                return resp.status_code == 200
        except Exception:
            return True  # Treat transient network failures as unknown/active

    def submit_application(self, payload: ConnectorSubmissionPayload) -> ConnectorSubmissionResult:
        if not self.api_key:
            return ConnectorSubmissionResult(
                submitted=False,
                channel="manual_fallback",
                manual_apply_url=payload.apply_url or payload.job_url,
                message=(
                    "GREENHOUSE_API_KEY is not configured. Open the Greenhouse application page "
                    "to submit with your prepared documents."
                ),
            )

        board_token = payload.metadata.get("board_token")
        job_id = payload.metadata.get("job_id")
        if not board_token and payload.job_external_id and ":" in payload.job_external_id:
            board_token, job_id = payload.job_external_id.split(":", 1)
        if not board_token or not job_id:
            return ConnectorSubmissionResult(
                submitted=False,
                channel="manual_fallback",
                manual_apply_url=payload.apply_url or payload.job_url,
                error="Missing Greenhouse board_token/job_id metadata.",
                message="Could not determine Greenhouse API target. Complete manually.",
            )

        parts = (payload.full_name or "Candidate").strip().split(" ", 1)
        first_name = parts[0]
        last_name = parts[1] if len(parts) > 1 else "-"

        url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs/{job_id}"
        auth_header = base64.b64encode(f"{self.api_key}:".encode("utf-8")).decode("utf-8")
        headers = {"Authorization": f"Basic {auth_header}"}

        form_data = {
            "first_name": first_name,
            "last_name": last_name,
            "email": payload.email,
            "phone": payload.phone or "",
            "cover_letter_text": payload.cover_letter_text,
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
                resp = client.post(url, headers=headers, data=form_data, files=files)
            if resp.status_code in (200, 201):
                body = resp.json() if resp.content else {}
                ref = str(body.get("id") or f"gh-{board_token}-{job_id}")
                return ConnectorSubmissionResult(
                    submitted=True,
                    channel="greenhouse_api",
                    reference=ref,
                    message="Application submitted via official Greenhouse API.",
                )
            return ConnectorSubmissionResult(
                submitted=False,
                channel="greenhouse_api",
                manual_apply_url=payload.apply_url or payload.job_url,
                error=f"Greenhouse API returned HTTP {resp.status_code}",
                message=(
                    f"Greenhouse API rejected submission (HTTP {resp.status_code}). "
                    "Verify your API key permissions or complete manually."
                ),
            )
        except Exception as exc:
            logger.error("Greenhouse submission failed: %s", safe_error_summary(exc))
            return ConnectorSubmissionResult(
                submitted=False,
                channel="greenhouse_api",
                manual_apply_url=payload.apply_url or payload.job_url,
                error=safe_error_summary(exc)["message"],
                message="Greenhouse API submission failed due to a network or API error.",
            )
