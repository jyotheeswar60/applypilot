"""FastAPI main application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import (
    applications,
    auth,
    health,
    insights,
    jobs,
    notifications,
    preferences,
    resume,
    session,
    settings as settings_route,
)
from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.logging import configure_logging, get_logger, safe_error_summary
from app.core.rate_limit import RateLimitMiddleware
import app.models  # noqa: F401

settings = get_settings()
configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure tables exist in development/test when running without Alembic bootstrap
    if settings.app_env in {"development", "test"}:
        Base.metadata.create_all(bind=engine)
    logger.info("%s starting (env=%s, ai_mode=%s)", settings.app_name, settings.app_env, "openai" if settings.is_openai_configured else "deterministic_fallback")
    yield
    logger.info("%s shutting down", settings.app_name)


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description=(
        "Production-grade multi-user AI Job Application Agent targeting India. "
        "Includes 9 specialized AI agents, compliant job/ATS connectors, mandatory "
        "human approval with SHA-256 content-hash locking, and full audit tracking."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Security & middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Session-Token", "X-Cron-Secret"],
)
app.add_middleware(RateLimitMiddleware)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if settings.app_env == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    summary = safe_error_summary(exc)
    logger.error("Unhandled exception: %s", summary)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal error occurred. Please try again later."},
    )


# Register versioned REST API routers (Guest anonymous sessions + optional Registered Auth)
prefix = settings.api_v1_prefix
app.include_router(health.router)
app.include_router(health.router, prefix=prefix)
app.include_router(session.router, prefix=prefix)
app.include_router(auth.router, prefix=prefix)
app.include_router(resume.router, prefix=prefix)
app.include_router(preferences.router, prefix=prefix)
app.include_router(jobs.router, prefix=prefix)
app.include_router(applications.router, prefix=prefix)
app.include_router(insights.router, prefix=prefix)
app.include_router(notifications.router, prefix=prefix)
app.include_router(settings_route.router, prefix=prefix)

# Serve pure HTML/CSS/JS frontend from ../web when present (single-server local mode)
WEB_DIR = Path(__file__).resolve().parents[2] / "web"
if WEB_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    @app.get("/index.html", include_in_schema=False)
    def serve_web_index() -> FileResponse:
        return FileResponse(str(WEB_DIR / "index.html"))

    @app.get("/styles.css", include_in_schema=False)
    def serve_web_css() -> FileResponse:
        return FileResponse(str(WEB_DIR / "styles.css"), media_type="text/css")

    @app.get("/app.js", include_in_schema=False)
    def serve_web_js() -> FileResponse:
        return FileResponse(str(WEB_DIR / "app.js"), media_type="application/javascript")
