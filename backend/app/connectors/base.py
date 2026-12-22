"""Base connector interface, DTOs, and compliance guards."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional
from urllib.parse import quote_plus


@dataclass
class DiscoveredJob:
    title: str
    company: str
    location: str
    description: str
    source: str
    job_url: str
    external_id: Optional[str] = None
    apply_url: Optional[str] = None
    salary: Optional[str] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    experience: Optional[str] = None
    employment_type: Optional[str] = None
    work_mode: Optional[str] = None
    required_skills: list[str] = field(default_factory=list)
    supports_api_apply: bool = False
    posted_at: Optional[datetime] = None
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ConnectorSearchParams:
    query: str = ""
    skills: list[str] = field(default_factory=list)
    location: str = "India"
    experience_level: Optional[str] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    employment_type: Optional[str] = None
    work_mode: Optional[str] = None
    posted_within_days: Optional[int] = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ConnectorSearchResult:
    source: str
    status: str  # "ok" | "requires_credentials" | "manual_only" | "error" | "skipped"
    jobs: list[DiscoveredJob] = field(default_factory=list)
    message: str = ""
    discovery_url: Optional[str] = None


@dataclass
class ConnectorSubmissionPayload:
    job_external_id: Optional[str]
    job_url: str
    apply_url: Optional[str]
    full_name: str
    email: str
    phone: Optional[str]
    resume_filename: str
    resume_bytes: bytes
    cover_letter_text: str
    screening_answers: dict[str, Any]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ConnectorSubmissionResult:
    submitted: bool
    channel: str
    reference: Optional[str] = None
    manual_apply_url: Optional[str] = None
    message: str = ""
    error: Optional[str] = None


class JobPlatformConnector(ABC):
    """Independent connector interface for each job platform or ATS."""

    platform: str = ""
    display_name: str = ""
    category: str = "job_board"  # "ats" | "job_board" | "career_feed"
    supports_discovery: bool = False
    supports_api_apply: bool = False
    automation_policy: str = ""
    setup_instructions: str = ""

    @abstractmethod
    def credentials_configured(self) -> bool:
        """Return True if required authorized credentials are present."""

    def get_status(self) -> dict[str, Any]:
        configured = self.credentials_configured()
        if self.supports_api_apply and configured:
            status = "connected"
        elif self.supports_discovery and not self.supports_api_apply:
            status = "public_discovery_only"
        elif not configured and self.supports_api_apply:
            status = "requires_credentials"
        else:
            status = "manual_workflow"
        return {
            "platform": self.platform,
            "display_name": self.display_name,
            "category": self.category,
            "supports_discovery": self.supports_discovery,
            "supports_api_apply": self.supports_api_apply,
            "credentials_configured": configured,
            "automation_policy": self.automation_policy,
            "setup_instructions": self.setup_instructions,
            "status": status,
        }

    @abstractmethod
    def search_jobs(self, params: ConnectorSearchParams) -> ConnectorSearchResult:
        """Search permitted APIs/feeds or return a discovery URL for manual review."""

    def check_job_active(self, job_url: str, external_id: Optional[str] = None) -> bool:
        """Best-effort vacancy availability check. Defaults to True when unsupported."""
        return True

    def submit_application(self, payload: ConnectorSubmissionPayload) -> ConnectorSubmissionResult:
        """Submit via authorized API only. Defaults to honest manual fallback."""
        return ConnectorSubmissionResult(
            submitted=False,
            channel="manual_fallback",
            manual_apply_url=payload.apply_url or payload.job_url,
            message=(
                f"{self.display_name} does not permit unauthorized automated submissions. "
                "Please open the original application URL and attach your prepared documents."
            ),
        )


def encode_query(text: str) -> str:
    return quote_plus((text or "").strip())


_CITY_ALIASES: dict[str, set[str]] = {
    "bengaluru": {"bengaluru", "bangalore", "blr"},
    "bangalore": {"bengaluru", "bangalore", "blr"},
    "gurugram": {"gurugram", "gurgaon", "ncr"},
    "gurgaon": {"gurugram", "gurgaon", "ncr"},
    "delhi": {"delhi", "new delhi", "ncr"},
    "new delhi": {"delhi", "new delhi", "ncr"},
    "mumbai": {"mumbai", "bombay", "navi mumbai", "thane"},
    "chennai": {"chennai", "madras"},
    "kolkata": {"kolkata", "calcutta"},
    "hyderabad": {"hyderabad", "hyd", "secunderabad"},
    "pune": {"pune", "hinjewadi"},
    "noida": {"noida", "greater noida", "ncr"},
}

_INDIA_MARKERS = {
    "india", "bengaluru", "bangalore", "hyderabad", "pune", "mumbai", "delhi",
    "new delhi", "noida", "gurugram", "gurgaon", "chennai", "kolkata",
    "ahmedabad", "jaipur", "kochi", "indore", "chandigarh", "coimbatore",
    "surat", "nagpur", "thiruvananthapuram", "bhubaneswar", "remote",
}


def location_matches(requested_location: str, job_location: str) -> bool:
    """Smart Indian location matching handling city aliases and remote roles."""
    req = (requested_location or "").strip().lower()
    loc = (job_location or "").strip().lower()
    if not req:
        return True
    if "remote" in loc or "anywhere" in loc:
        return True
    if req == "india":
        return any(marker in loc for marker in _INDIA_MARKERS)
    aliases = _CITY_ALIASES.get(req, {req})
    return any(alias in loc for alias in aliases)

