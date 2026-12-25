"""Centralized freemium access control & daily usage limits (server-side, zero client trust).

Access tiers:
- GUEST: anonymous workspace (`anon-*@session.applypilot.local`), immediate access with daily fair-use limits.
- REGISTERED: free registered account, unlocks advanced AI tools, multiple resumes, approval/tracking, cross-device sync.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.activity import ActivityLog
from app.models.user import User

ANON_DOMAIN = "@session.applypilot.local"


def is_guest_user(user: User) -> bool:
    """Derive guest status strictly from server-side identity — never from client headers."""
    return (user.email or "").lower().endswith(ANON_DOMAIN)


def get_tier_limits(is_guest: bool) -> dict[str, int]:
    s = get_settings()
    if is_guest:
        return {
            "max_resumes": s.guest_max_resumes,
            "resume_analyses_per_day": s.guest_resume_analyses_per_day,
            "job_matches_per_search": s.guest_job_matches_per_search,
            "cover_letters_per_day": s.guest_cover_letters_per_day,
            "ai_requests_per_day": s.guest_ai_requests_per_day,
        }
    return {
        "max_resumes": s.registered_max_resumes,
        "resume_analyses_per_day": s.registered_resume_analyses_per_day,
        "job_matches_per_search": s.registered_job_matches_per_search,
        "cover_letters_per_day": s.registered_cover_letters_per_day,
        "ai_requests_per_day": s.registered_ai_requests_per_day,
    }


def _count_today_usage(db: Session, user_id: str, action: str) -> int:
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    rows = (
        db.query(ActivityLog)
        .filter(ActivityLog.user_id == user_id, ActivityLog.action == action)
        .all()
    )
    total = 0
    for row in rows:
        dt = row.created_at
        if dt is None:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt >= since:
            total += 1
    return total


def get_usage_summary(db: Session, user: User) -> dict[str, Any]:
    guest = is_guest_user(user)
    limits = get_tier_limits(guest)
    analyses_used = _count_today_usage(db, user.id, "usage_resume_analysis")
    cl_used = _count_today_usage(db, user.id, "usage_cover_letter")
    ai_used = _count_today_usage(db, user.id, "usage_ai_request")
    return {
        "tier": "guest" if guest else "registered",
        "is_guest": guest,
        "limits": limits,
        "used": {
            "resume_analyses_today": analyses_used,
            "cover_letters_today": cl_used,
            "ai_requests_today": ai_used,
        },
        "remaining": {
            "resume_analyses_today": max(0, limits["resume_analyses_per_day"] - analyses_used),
            "cover_letters_today": max(0, limits["cover_letters_per_day"] - cl_used),
            "ai_requests_today": max(0, limits["ai_requests_per_day"] - ai_used),
        },
        "features": {
            "basic_resume_analysis": True,
            "basic_job_discovery": True,
            "sample_cover_letter": True,
            "skill_gap_roadmap": not guest,
            "interview_prep": not guest,
            "application_approval": not guest,
            "application_tracker": not guest,
            "autopilot": not guest,
            "multiple_resumes": not guest,
        },
    }


def check_and_record_usage(
    db: Session,
    user: User,
    *,
    action: str,
    limit_key: str,
    friendly_name: str,
) -> None:
    """Enforce daily fair-use limit on the server; raises HTTP 429 when reached."""
    guest = is_guest_user(user)
    limits = get_tier_limits(guest)
    max_allowed = limits[limit_key]
    used = _count_today_usage(db, user.id, action)
    if used >= max_allowed:
        hint = (
            " Create a free ApplyPilot account to unlock higher daily limits."
            if guest
            else " Please try again tomorrow."
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily limit reached for {friendly_name} ({used}/{max_allowed}).{hint}",
        )
    db.add(ActivityLog(user_id=user.id, action=action, details={"tier": "guest" if guest else "registered"}))
    db.commit()


def require_registered_user(current_user: User = Depends(get_current_user)) -> User:
    """FastAPI dependency blocking anonymous guest sessions from registered-only features."""
    if is_guest_user(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Free ApplyPilot account required to unlock this feature. Create an account to save your progress and continue.",
        )
    return current_user
