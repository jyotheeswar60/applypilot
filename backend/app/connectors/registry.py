"""Connector registry supporting global env config and per-user ConnectorConfig overrides."""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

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
from app.connectors.public_feeds import ArbeitnowConnector, RemotiveConnector
from app.core.security import decrypt_field
from app.models.user import ConnectorConfig

DEFAULT_ENABLED_PLATFORMS = {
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
}


def _load_user_configs(db: Optional[Session], user_id: Optional[str]) -> dict[str, ConnectorConfig]:
    if db is None or not user_id:
        return {}
    rows = db.query(ConnectorConfig).filter(ConnectorConfig.user_id == user_id).all()
    return {row.platform.lower().strip(): row for row in rows}


def get_all_connectors(
    db: Optional[Session] = None,
    user_id: Optional[str] = None,
) -> dict[str, JobPlatformConnector]:
    """Build connector instances, merging per-user saved configs & encrypted API keys."""
    user_cfgs = _load_user_configs(db, user_id)

    gh_cfg = user_cfgs.get("greenhouse")
    gh_key = decrypt_field(gh_cfg.encrypted_credential) if gh_cfg and gh_cfg.encrypted_credential else None
    gh_boards = (gh_cfg.config_json or {}).get("boards") if gh_cfg else None

    lv_cfg = user_cfgs.get("lever")
    lv_key = decrypt_field(lv_cfg.encrypted_credential) if lv_cfg and lv_cfg.encrypted_credential else None
    lv_companies = (lv_cfg.config_json or {}).get("companies") if lv_cfg else None

    connectors: list[JobPlatformConnector] = [
        GreenhouseConnector(api_key=gh_key, default_boards=gh_boards if gh_boards else None),
        LeverConnector(api_key=lv_key, default_companies=lv_companies if lv_companies else None),
        RemotiveConnector(),
        ArbeitnowConnector(),
        CompanyCareerConnector(),
        LinkedInConnector(),
        NaukriConnector(),
        IndeedConnector(),
        WellfoundConnector(),
        InternshalaConnector(),
    ]
    return {c.platform: c for c in connectors}


def get_connector(
    platform: str,
    db: Optional[Session] = None,
    user_id: Optional[str] = None,
) -> JobPlatformConnector | None:
    return get_all_connectors(db=db, user_id=user_id).get((platform or "").lower().strip())


def list_connector_statuses(
    db: Optional[Session] = None,
    user_id: Optional[str] = None,
) -> list[dict]:
    """Return honest live status + non-secret saved settings for every platform."""
    user_cfgs = _load_user_configs(db, user_id)
    connectors = get_all_connectors(db=db, user_id=user_id)
    statuses: list[dict] = []

    for platform, connector in connectors.items():
        info = connector.get_status()
        cfg = user_cfgs.get(platform)
        info["is_enabled"] = cfg.is_enabled if cfg is not None else True
        info["saved_config"] = (cfg.config_json or {}) if cfg is not None else {}
        if cfg is not None and cfg.encrypted_credential:
            info["credentials_configured"] = True
        statuses.append(info)
    return statuses


def get_user_connector_search_extras(db: Session, user_id: str) -> dict:
    """Extract saved boards, company slugs, and career feed URLs for a user's searches."""
    user_cfgs = _load_user_configs(db, user_id)
    gh = user_cfgs.get("greenhouse")
    lv = user_cfgs.get("lever")
    cc = user_cfgs.get("company_career")
    return {
        "greenhouse_boards": (gh.config_json or {}).get("boards", []) if gh and gh.is_enabled else [],
        "lever_companies": (lv.config_json or {}).get("companies", []) if lv and lv.is_enabled else [],
        "career_feed_urls": (cc.config_json or {}).get("feed_urls", []) if cc and cc.is_enabled else [],
    }
