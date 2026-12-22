"""OpenAI API client wrapper with Structured Outputs, retries, and honest fallback flag."""

from __future__ import annotations

import json
import time
from typing import Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.core.logging import get_logger, safe_error_summary

logger = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


class AIClientError(RuntimeError):
    """Raised when an AI call fails unrecoverably."""


class AIClient:
    """Thin wrapper over OpenAI Chat Completions / Structured Outputs."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._client = None

    @property
    def is_available(self) -> bool:
        return self.settings.is_openai_configured

    def _get_client(self):  # type: ignore[no-untyped-def]
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(
                api_key=self.settings.openai_api_key,
                timeout=self.settings.openai_timeout_seconds,
                max_retries=self.settings.openai_max_retries,
            )
        return self._client

    def structured_completion(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: Type[T],
        temperature: float = 0.1,
    ) -> Optional[T]:
        """Call OpenAI with Pydantic-enforced Structured Output.

        Returns None if OPENAI_API_KEY is not configured or the API fails, so callers
        can degrade cleanly to deterministic non-fabricating logic while recording
        `ai_mode = "deterministic_fallback"`.
        """
        if not self.is_available:
            return None

        client = self._get_client()
        last_error: Optional[Exception] = None

        for attempt in range(1, max(1, self.settings.openai_max_retries) + 1):
            try:
                # Try OpenAI Structured Outputs parse API first
                if hasattr(client.beta.chat.completions, "parse"):
                    completion = client.beta.chat.completions.parse(
                        model=self.settings.openai_model,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        response_format=response_model,
                        temperature=temperature,
                    )
                    parsed = completion.choices[0].message.parsed
                    if parsed is not None:
                        return parsed

                # Fallback to JSON mode + Pydantic validation
                schema_hint = json.dumps(response_model.model_json_schema(), indent=2)
                completion = client.chat.completions.create(
                    model=self.settings.openai_model,
                    messages=[
                        {"role": "system", "content": f"{system_prompt}\nReturn valid JSON matching schema:\n{schema_hint}"},
                        {"role": "user", "content": user_prompt},
                    ],
                    response_format={"type": "json_object"},
                    temperature=temperature,
                )
                raw = completion.choices[0].message.content or "{}"
                return response_model.model_validate_json(raw)
            except (ValidationError, Exception) as exc:
                last_error = exc
                logger.warning(
                    "OpenAI structured call attempt %d failed: %s",
                    attempt,
                    safe_error_summary(exc),
                )
                if attempt < self.settings.openai_max_retries:
                    time.sleep(min(2 ** attempt, 6))

        logger.error("OpenAI structured call exhausted retries: %s", safe_error_summary(last_error) if last_error else "unknown")
        return None

    def text_completion(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 900,
    ) -> Optional[str]:
        """Generate grounded text via OpenAI. Returns None if unavailable or on error."""
        if not self.is_available:
            return None

        client = self._get_client()
        for attempt in range(1, max(1, self.settings.openai_max_retries) + 1):
            try:
                completion = client.chat.completions.create(
                    model=self.settings.openai_model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                content = (completion.choices[0].message.content or "").strip()
                if content:
                    return content
            except Exception as exc:
                logger.warning(
                    "OpenAI text call attempt %d failed: %s",
                    attempt,
                    safe_error_summary(exc),
                )
                if attempt < self.settings.openai_max_retries:
                    time.sleep(min(2 ** attempt, 6))
        return None
