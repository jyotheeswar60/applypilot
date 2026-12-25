"""Lightweight sliding-window rate limiter middleware (in-memory with optional Redis)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.config import get_settings


class _InMemoryLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(window_seconds - (now - dq[0])))
                return False, retry_after
            dq.append(now)
            return True, 0


_limiter = _InMemoryLimiter()


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        settings = get_settings()
        path = request.url.path

        if path in {"/health", "/api/v1/health", "/docs", "/redoc", "/openapi.json"}:
            return await call_next(request)

        if settings.app_env == "test":
            return await call_next(request)

        fwd = request.headers.get("x-forwarded-for") or ""
        client_ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")
        is_auth = "/auth/" in path
        limit = settings.auth_rate_limit_per_minute if is_auth else settings.rate_limit_requests_per_minute
        bucket_key = f"{'auth' if is_auth else 'api'}:{client_ip}"

        allowed, retry_after = _limiter.allow(bucket_key, limit=limit, window_seconds=60)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Rate limit exceeded. Please try again shortly.",
                    "retry_after_seconds": retry_after,
                },
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)
