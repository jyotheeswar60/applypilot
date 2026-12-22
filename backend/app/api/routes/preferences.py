"""Job preferences routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agents.candidate_profile import CandidateProfileAgent
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.resume import JobPreferenceOut, JobPreferenceUpdate

router = APIRouter(prefix="/preferences", tags=["Preferences"])
_profile_agent = CandidateProfileAgent()


@router.get("", response_model=JobPreferenceOut)
def get_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _profile_agent.get_or_create_preferences(db, current_user.id)


@router.put("", response_model=JobPreferenceOut)
def update_preferences(
    payload: JobPreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _profile_agent.update_preferences(db, current_user.id, payload)
