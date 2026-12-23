"""Optional SMTP email notification sender (graceful no-op when SMTP is unconfigured)."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage

from app.core.config import get_settings
from app.core.logging import get_logger, safe_error_summary

logger = get_logger(__name__)


def is_smtp_configured() -> bool:
    settings = get_settings()
    return bool(settings.smtp_host and settings.smtp_from_email)


def send_email_notification(*, to_email: str, subject: str, body: str) -> bool:
    """Send a plain-text notification email via SMTP.

    Returns True if delivered, False if SMTP is not configured or delivery fails.
    Never raises so core API workflows remain resilient.
    """
    settings = get_settings()
    if not is_smtp_configured() or not to_email:
        return False

    msg = EmailMessage()
    msg["Subject"] = f"[{settings.app_name}] {subject}"
    msg["From"] = settings.smtp_from_email
    msg["To"] = to_email
    msg.set_content(body)

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("SMTP notification failed: %s", safe_error_summary(exc))
        return False
