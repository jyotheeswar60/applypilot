"""Scheduled background automation tasks for discovery, matching, and approved submissions."""

from __future__ import annotations

from app.agents.application_submission import ApplicationSubmissionAgent, SubmissionBlockedError
from app.agents.candidate_profile import CandidateProfileAgent
from app.agents.job_discovery import JobDiscoveryAgent
from app.agents.job_matching import JobMatchingAgent
from app.connectors.registry import get_all_connectors, get_user_connector_search_extras
from app.core.database import SessionLocal
from app.core.logging import get_logger, safe_error_summary
from app.models.activity import ActivityLog, Notification
from app.models.application import Application, ApplicationStatus
from app.models.user import User, UserSettings
from app.schemas.job import JobSearchRequest
from app.tasks.celery_app import celery_app

logger = get_logger(__name__)


@celery_app.task(name="app.tasks.scheduled_jobs.run_scheduled_job_discovery")
def run_scheduled_job_discovery() -> dict:
    """Search jobs for all active users according to their preferences and notify about strong matches.

    NEVER submits any application automatically without explicit human approval.
    """
    db = SessionLocal()
    discovery_agent = JobDiscoveryAgent()
    matching_agent = JobMatchingAgent()
    profile_agent = CandidateProfileAgent()

    processed_users = 0
    total_new_jobs = 0
    total_notifications = 0

    try:
        users = db.query(User).filter(User.is_active.is_(True)).all()
        for user in users:
            try:
                user_settings = db.query(UserSettings).filter(UserSettings.user_id == user.id).first()
                prefs = profile_agent.get_or_create_preferences(db, user.id)
                profile = profile_agent.serialize_profile(profile_agent.get_or_create_profile(db, user))

                query = prefs.preferred_roles[0] if prefs.preferred_roles else ""
                location = prefs.preferred_locations[0] if prefs.preferred_locations else "India"
                sources = user_settings.enabled_sources if user_settings else []
                min_score = user_settings.minimum_match_score if user_settings else 65

                saved_extras = get_user_connector_search_extras(db, user.id)
                req = JobSearchRequest(
                    query=query,
                    skills=(profile.get("skills") or {}).get("technical", [])[:5],
                    location=location,
                    employment_type=prefs.employment_type,
                    work_mode=prefs.work_mode,
                    sources=sources,
                    greenhouse_boards=saved_extras["greenhouse_boards"],
                    lever_companies=saved_extras["lever_companies"],
                    career_feed_urls=saved_extras["career_feed_urls"],
                )
                user_discovery = JobDiscoveryAgent(connectors=get_all_connectors(db=db, user_id=user.id))
                jobs, new_added, _dupes, _reports = user_discovery.search_and_store(db, req)
                total_new_jobs += new_added

                strong_count = 0
                for job in jobs:
                    match = matching_agent.score_and_save(
                        db,
                        user_id=user.id,
                        profile=profile,
                        preferences={
                            "preferred_roles": prefs.preferred_roles,
                            "preferred_locations": prefs.preferred_locations,
                            "salary_min": prefs.salary_min,
                            "salary_max": prefs.salary_max,
                            "work_mode": prefs.work_mode,
                            "willing_to_relocate": prefs.willing_to_relocate,
                        },
                        job=job,
                    )
                    if match.match_score >= min_score:
                        strong_count += 1

                if strong_count > 0:
                    db.add(
                        Notification(
                            user_id=user.id,
                            notification_type="scheduled_matches",
                            message=f"Scheduled search found {strong_count} role(s) matching your profile (>= {min_score}%).",
                            metadata_json={"strong_matches": strong_count},
                        )
                    )
                    total_notifications += 1

                db.add(
                    ActivityLog(
                        user_id=user.id,
                        action="scheduled_discovery_completed",
                        details={"new_jobs": new_added, "strong_matches": strong_count},
                    )
                )
                db.commit()
                processed_users += 1
            except Exception as exc:
                db.rollback()
                logger.warning("Scheduled search failed for user %s: %s", user.id, safe_error_summary(exc))
    finally:
        db.close()

    return {
        "processed_users": processed_users,
        "total_new_jobs": total_new_jobs,
        "total_notifications": total_notifications,
    }


@celery_app.task(name="app.tasks.scheduled_jobs.submit_approved_application_task")
def submit_approved_application_task(application_id: str) -> dict:
    """Execute submission for an explicitly approved application."""
    db = SessionLocal()
    agent = ApplicationSubmissionAgent()
    try:
        app_obj = db.query(Application).filter(Application.id == application_id).first()
        if app_obj is None:
            return {"ok": False, "error": "Application not found"}
        if app_obj.status == ApplicationStatus.SUBMITTED:
            return {"ok": True, "already_submitted": True, "application_id": application_id}
        result = agent.submit_approved(db, app_obj)
        return result.model_dump()
    except SubmissionBlockedError as exc:
        return {"ok": False, "blocked": True, "message": str(exc)}
    except Exception as exc:
        logger.error("Background submission failed for %s: %s", application_id, safe_error_summary(exc))
        return {"ok": False, "error": safe_error_summary(exc)["message"]}
    finally:
        db.close()
