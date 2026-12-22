"""Agent 7: Application Preparation Agent.

Prepares verified application answers and flags unknown or sensitive declarations
(e.g. sponsorship, legal eligibility, exact salary, notice buyout) for user review.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field

from app.models.job import Job
from app.prompts.agent_prompts import APPLICATION_PREPARATION_PROMPT, wrap_untrusted_text
from app.schemas.application import ScreeningAnswerItem
from app.services.ai_client import AIClient

_SENSITIVE_KEYWORDS = (
    "visa",
    "sponsor",
    "authorized",
    "legally eligible",
    "work authorization",
    "citizenship",
    "disability",
    "veteran",
    "criminal",
    "background check",
    "notice buyout",
    "gender",
    "race",
    "ethnicity",
)

DEFAULT_SCREENING_QUESTIONS = [
    "What is your current city and willingness to relocate?",
    "What is your notice period / earliest availability?",
    "What is your expected annual compensation (INR LPA)?",
    "Are you legally authorized to work in India without employer sponsorship?",
]


class _ScreeningAnswersBatch(BaseModel):
    answers: list[ScreeningAnswerItem] = Field(default_factory=list)


class ApplicationPreparationAgent:
    """Agent 7: Assembles verified screening answers and never guesses sensitive declarations."""

    def __init__(self, ai_client: AIClient | None = None) -> None:
        self.ai_client = ai_client or AIClient()

    def prepare_answers(
        self,
        *,
        profile: dict[str, Any],
        preferences: dict[str, Any],
        job: Job,
        questions: list[str] | None = None,
    ) -> tuple[dict[str, Any], str]:
        """Return (screening_answers_dict, ai_mode)."""
        q_list = list(dict.fromkeys([*DEFAULT_SCREENING_QUESTIONS, *(questions or [])]))

        if self.ai_client.is_available:
            safe_context = {
                "full_name": profile.get("full_name"),
                "current_city": profile.get("current_city"),
                "willing_to_relocate": profile.get("willing_to_relocate"),
                "notice_period": profile.get("notice_period") or preferences.get("notice_period"),
                "availability": profile.get("availability"),
                "expected_salary_lpa": profile.get("expected_salary_lpa"),
                "total_experience_years": profile.get("total_experience_years"),
            }
            prompt = (
                f"Job: {job.title} at {job.company}\n"
                f"Verified Candidate Facts:\n{json.dumps(safe_context, default=str)}\n"
                f"Questions to answer:\n{json.dumps(q_list)}\n\n"
                + wrap_untrusted_text("untrusted_job_description", (job.description or "")[:3000])
            )
            ai_batch = self.ai_client.structured_completion(
                system_prompt=APPLICATION_PREPARATION_PROMPT,
                user_prompt=prompt,
                response_model=_ScreeningAnswersBatch,
                temperature=0.0,
            )
            if ai_batch is not None and ai_batch.answers:
                # Enforce safety: never auto-answer sensitive legal/sponsorship declarations
                items = []
                for item in ai_batch.answers:
                    if any(k in item.question.lower() for k in _SENSITIVE_KEYWORDS):
                        items.append(
                            ScreeningAnswerItem(
                                question=item.question,
                                answer=None,
                                verified=False,
                                needs_user_input=True,
                                reason="Sensitive/legal declaration requires explicit user confirmation.",
                            ).model_dump()
                        )
                    else:
                        items.append(item.model_dump())
                return {"items": items}, "openai"

        # Deterministic verified-only answer assembly
        items_out: list[dict[str, Any]] = []
        city = profile.get("current_city")
        relocate = profile.get("willing_to_relocate")
        notice = profile.get("notice_period") or preferences.get("notice_period")
        availability = profile.get("availability")
        expected_sal = profile.get("expected_salary_lpa") or (
            str(preferences["salary_min"]) if preferences.get("salary_min") else None
        )

        for q in q_list:
            ql = q.lower()
            if any(k in ql for k in _SENSITIVE_KEYWORDS):
                items_out.append(
                    ScreeningAnswerItem(
                        question=q,
                        answer=None,
                        verified=False,
                        needs_user_input=True,
                        reason="Sensitive/legal eligibility declaration must be confirmed directly by the candidate.",
                    ).model_dump()
                )
            elif "city" in ql or "relocate" in ql:
                if city:
                    rel_text = "willing to relocate" if relocate is True else "not willing to relocate" if relocate is False else "relocation preference not specified"
                    items_out.append(
                        ScreeningAnswerItem(
                            question=q,
                            answer=f"Currently based in {city} ({rel_text}).",
                            verified=relocate is not None,
                            needs_user_input=relocate is None,
                            reason=None if relocate is not None else "Please confirm willingness to relocate.",
                        ).model_dump()
                    )
                else:
                    items_out.append(
                        ScreeningAnswerItem(
                            question=q,
                            answer=None,
                            verified=False,
                            needs_user_input=True,
                            reason="Current city is missing from your profile.",
                        ).model_dump()
                    )
            elif "notice" in ql or "availability" in ql:
                if notice or availability:
                    ans = " — ".join(x for x in [notice, availability] if x)
                    items_out.append(
                        ScreeningAnswerItem(
                            question=q,
                            answer=ans,
                            verified=True,
                            needs_user_input=False,
                        ).model_dump()
                    )
                else:
                    items_out.append(
                        ScreeningAnswerItem(
                            question=q,
                            answer=None,
                            verified=False,
                            needs_user_input=True,
                            reason="Please add your notice period / availability.",
                        ).model_dump()
                    )
            elif "salary" in ql or "compensation" in ql or "ctc" in ql:
                if expected_sal:
                    items_out.append(
                        ScreeningAnswerItem(
                            question=q,
                            answer=f"{expected_sal} LPA (INR)",
                            verified=True,
                            needs_user_input=False,
                        ).model_dump()
                    )
                else:
                    items_out.append(
                        ScreeningAnswerItem(
                            question=q,
                            answer=None,
                            verified=False,
                            needs_user_input=True,
                            reason="Expected salary is not set in your profile; please enter it before approval.",
                        ).model_dump()
                    )
            else:
                items_out.append(
                    ScreeningAnswerItem(
                        question=q,
                        answer=None,
                        verified=False,
                        needs_user_input=True,
                        reason="No verified answer found in candidate profile.",
                    ).model_dump()
                )

        return {"items": items_out}, "deterministic_fallback"
