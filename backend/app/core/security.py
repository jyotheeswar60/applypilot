"""Password hashing, JWT management, field encryption, and approval content hashing."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def create_access_token(
    subject: str,
    expires_delta: Optional[timedelta] = None,
    extra_claims: Optional[dict[str, Any]] = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT access token. Returns (token, jti, expires_at)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.access_token_expire_minutes)
    )
    jti = str(uuid.uuid4())
    payload: dict[str, Any] = {
        "sub": str(subject),
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "type": "access",
    }
    if extra_claims:
        payload.update(extra_claims)
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, expire


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token. Raises jwt.PyJWTError on failure."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.secret_key,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "exp", "jti"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload


def generate_reset_token() -> tuple[str, str]:
    """Generate a high-entropy password reset token and its SHA-256 digest."""
    raw = secrets.token_urlsafe(32)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw, digest


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _get_fernet() -> Optional[Fernet]:
    settings = get_settings()
    key = settings.encryption_key.strip()
    if not key:
        return None
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError):
        # Derive a valid Fernet key deterministically from the configured value
        derived = base64.urlsafe_b64encode(hashlib.sha256(key.encode("utf-8")).digest())
        return Fernet(derived)


def encrypt_field(value: Optional[str]) -> Optional[str]:
    """Encrypt a sensitive string field at rest when ENCRYPTION_KEY is configured."""
    if value is None or value == "":
        return value
    fernet = _get_fernet()
    if fernet is None:
        return value
    token = fernet.encrypt(value.encode("utf-8")).decode("utf-8")
    return f"enc::{token}"


def decrypt_field(value: Optional[str]) -> Optional[str]:
    """Decrypt a previously encrypted field; passes through unencrypted values."""
    if value is None or not value.startswith("enc::"):
        return value
    fernet = _get_fernet()
    if fernet is None:
        return None
    raw = value[5:]
    try:
        return fernet.decrypt(raw.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None


def compute_application_content_hash(
    *,
    job_id: str,
    resume_content: Any,
    cover_letter_content: str,
    screening_answers: Any,
) -> str:
    """Compute a canonical SHA-256 hash over the exact approved application snapshot.

    Any edit to resume, cover letter, screening answers, or target job produces a
    different hash and automatically invalidates prior approval.
    """
    canonical_payload = {
        "job_id": str(job_id),
        "resume_content": resume_content,
        "cover_letter_content": cover_letter_content or "",
        "screening_answers": screening_answers or {},
    }
    serialized = json.dumps(canonical_payload, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def compute_job_fingerprint(title: str, company: str, location: str, job_url: str) -> str:
    """Normalized deduplication hash for job listings."""
    norm_title = " ".join((title or "").lower().split())
    norm_company = " ".join((company or "").lower().split())
    norm_loc = " ".join((location or "").lower().split())
    norm_url = (job_url or "").split("?")[0].rstrip("/").lower()
    raw = f"{norm_company}|{norm_title}|{norm_loc}|{norm_url}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
