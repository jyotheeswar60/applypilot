"""Permitted company career RSS/Atom and JSON-LD (Schema.org JobPosting) feed connector with SSRF protection."""

from __future__ import annotations

import ipaddress
import json
import socket
from datetime import datetime
from urllib.parse import urlparse

from bs4 import BeautifulSoup
import feedparser
import httpx

from app.connectors.base import (
    ConnectorSearchParams,
    ConnectorSearchResult,
    DiscoveredJob,
    JobPlatformConnector,
)
from app.core.logging import get_logger, safe_error_summary

logger = get_logger(__name__)


def _is_safe_public_url(url: str) -> bool:
    """Prevent SSRF by allowing only http(s) URLs resolving to non-private IP addresses."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or hostname.endswith(".local"):
        return False
    try:
        addr_info = socket.getaddrinfo(hostname, None)
        for info in addr_info:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                return False
    except (socket.gaierror, ValueError):
        return False
    return True


def _extract_json_ld_jobs(html: str, source_url: str) -> list[DiscoveredJob]:
    soup = BeautifulSoup(html, "html.parser")
    results: list[DiscoveredJob] = []
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or ""
        if not raw.strip():
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue

        items = payload if isinstance(payload, list) else [payload]
        for item in items:
            if not isinstance(item, dict):
                continue
            graph = item.get("@graph")
            if isinstance(graph, list):
                items.extend([g for g in graph if isinstance(g, dict)])
                continue
            if item.get("@type") != "JobPosting":
                continue

            org = item.get("hiringOrganization") or {}
            company = org.get("name") if isinstance(org, dict) else "Company Career Site"
            loc_obj = item.get("jobLocation") or {}
            if isinstance(loc_obj, list):
                loc_obj = loc_obj[0] if loc_obj else {}
            address = (loc_obj.get("address") or {}) if isinstance(loc_obj, dict) else {}
            loc_parts = [address.get("addressLocality"), address.get("addressRegion"), address.get("addressCountry")]
            location = ", ".join(str(p) for p in loc_parts if p) or "India"

            desc = BeautifulSoup(item.get("description") or "", "html.parser").get_text(" ")
            posted_at = None
            if item.get("datePosted"):
                try:
                    posted_at = datetime.fromisoformat(str(item["datePosted"]).replace("Z", "+00:00"))
                except ValueError:
                    posted_at = None

            results.append(
                DiscoveredJob(
                    external_id=str(item.get("identifier", {}).get("value")) if isinstance(item.get("identifier"), dict) else None,
                    title=str(item.get("title") or "Open Position"),
                    company=str(company or "Company Career Site"),
                    location=location,
                    description=" ".join(desc.split()),
                    source="company_career",
                    job_url=str(item.get("url") or source_url),
                    apply_url=str(item.get("url") or source_url),
                    employment_type=str(item.get("employmentType")) if item.get("employmentType") else None,
                    supports_api_apply=False,
                    posted_at=posted_at,
                )
            )
    return results


class CompanyCareerConnector(JobPlatformConnector):
    platform = "company_career"
    display_name = "Company Career Websites"
    category = "career_feed"
    supports_discovery = True
    supports_api_apply = False
    automation_policy = (
        "Reads permitted public RSS/Atom job feeds and Schema.org JSON-LD JobPosting metadata "
        "from company career URLs supplied by the user. Submissions link directly to the employer portal."
    )
    setup_instructions = (
        "Pass one or more public company career page or RSS feed URLs in `career_feed_urls` when searching."
    )

    def credentials_configured(self) -> bool:
        return True

    def search_jobs(self, params: ConnectorSearchParams) -> ConnectorSearchResult:
        feed_urls: list[str] = params.extra.get("career_feed_urls") or []
        if not feed_urls:
            return ConnectorSearchResult(
                source=self.platform,
                status="skipped",
                message="No company career feed URLs provided for this search.",
            )

        query_lower = (params.query or "").lower().strip()
        discovered: list[DiscoveredJob] = []
        warnings: list[str] = []

        with httpx.Client(timeout=15.0, follow_redirects=True) as client:
            for url in feed_urls:
                if not _is_safe_public_url(url):
                    warnings.append(f"Blocked unsafe or private URL: {url}")
                    continue
                try:
                    resp = client.get(url, headers={"User-Agent": "AIJobApplicationAgent/1.0 (+permitted-feed-reader)"})
                    resp.raise_for_status()
                    content_type = (resp.headers.get("content-type") or "").lower()
                    body = resp.text
                except Exception as exc:
                    logger.warning("Career feed fetch failed for %s: %s", url, safe_error_summary(exc))
                    warnings.append(f"Could not fetch {url}")
                    continue

                if "xml" in content_type or "rss" in content_type or body.lstrip().startswith("<?xml"):
                    parsed = feedparser.parse(body)
                    feed_title = parsed.feed.get("title") or urlparse(url).hostname or "Company Career Site"
                    for entry in parsed.entries:
                        title = entry.get("title") or "Open Role"
                        summary = BeautifulSoup(entry.get("summary") or "", "html.parser").get_text(" ")
                        if query_lower and query_lower not in title.lower() and query_lower not in summary.lower():
                            continue
                        link = entry.get("link") or url
                        discovered.append(
                            DiscoveredJob(
                                external_id=entry.get("id") or link,
                                title=title,
                                company=str(feed_title),
                                location=params.location or "India",
                                description=" ".join(summary.split()),
                                source=self.platform,
                                job_url=link,
                                apply_url=link,
                                supports_api_apply=False,
                            )
                        )
                else:
                    jobs = _extract_json_ld_jobs(body, url)
                    for job in jobs:
                        if query_lower and query_lower not in job.title.lower() and query_lower not in job.description.lower():
                            continue
                        discovered.append(job)

        msg = f"Discovered {len(discovered)} job(s) from {len(feed_urls)} career feed(s)."
        if warnings:
            msg += " Warnings: " + "; ".join(warnings)
        return ConnectorSearchResult(
            source=self.platform,
            status="ok" if discovered or not warnings else "error",
            jobs=discovered,
            message=msg,
        )
