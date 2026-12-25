"""Application settings loaded from environment variables."""

from __future__ import annotations

import secrets
from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "ApplyPilot"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    encryption_key: str = ""

    # URLs & CORS
    frontend_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Database
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/ai_job_agent"

    @field_validator("database_url", mode="after")
    @classmethod
    def _normalize_postgres_driver(cls, value: str) -> str:
        """Render/Heroku/Neon often supply postgres:// or postgresql:// URLs; force psycopg v3 driver."""
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://"):]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://"):]
        return value

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    job_search_interval_hours: int = 6

    # JWT
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    reset_token_expire_minutes: int = 30

    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_max_retries: int = 3
    openai_timeout_seconds: int = 45

    # Storage
    storage_backend: str = "local"  # "local" | "supabase"
    local_storage_dir: str = "./storage"
    max_resume_size_mb: int = 10
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "resumes"

    # Rate Limiting
    rate_limit_requests_per_minute: int = 120
    auth_rate_limit_per_minute: int = 20

    # Official Job Platform / ATS Credentials
    greenhouse_api_key: str = ""
    greenhouse_default_boards: str = ""
    lever_api_key: str = ""
    lever_default_companies: str = ""
    indeed_client_id: str = ""
    indeed_client_secret: str = ""
    linkedin_client_id: str = ""
    linkedin_client_secret: str = ""
    naukri_api_key: str = ""

    # Permitted Playwright workflow helper (disabled by default)
    playwright_enabled: bool = False
    playwright_headless: bool = True

    # SMTP Email notifications
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@example.com"
    smtp_use_tls: bool = True

    # Google OAuth 2.0 (Sign in with Google)
    # Create Web OAuth Client at https://console.cloud.google.com/apis/credentials
    google_client_id: str = ""

    # Anonymous session retention window (days)
    anonymous_session_retention_days: int = 30

    # Freemium usage limits (server-enforced; configurable via env vars)
    guest_max_resumes: int = 1
    guest_resume_analyses_per_day: int = 3
    guest_job_matches_per_search: int = 10
    guest_cover_letters_per_day: int = 2
    guest_ai_requests_per_day: int = 5

    registered_max_resumes: int = 10
    registered_resume_analyses_per_day: int = 30
    registered_job_matches_per_search: int = 200
    registered_cover_letters_per_day: int = 25
    registered_ai_requests_per_day: int = 100

    # Optional secret for GitHub Actions / external daily cron trigger
    cron_secret: str = ""

    # Comma-separated email allowlist for aggregate read-only Admin Overview
    admin_emails: str = ""

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def greenhouse_boards(self) -> List[str]:
        return [b.strip() for b in self.greenhouse_default_boards.split(",") if b.strip()]

    @property
    def lever_companies(self) -> List[str]:
        return [c.strip() for c in self.lever_default_companies.split(",") if c.strip()]

    @property
    def max_resume_size_bytes(self) -> int:
        return self.max_resume_size_mb * 1024 * 1024

    @property
    def is_openai_configured(self) -> bool:
        return bool(self.openai_api_key and self.openai_api_key.startswith("sk-"))


@lru_cache
def get_settings() -> Settings:
    return Settings()
