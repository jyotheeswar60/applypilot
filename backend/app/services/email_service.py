"""SMTP email sender supporting global env config, per-user personal SMTP, and attachments.

Returns clean diagnostics without leaking passwords or breaking core API workflows.
"""

from __future__ import annotations

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger, safe_error_summary
from app.core.security import decrypt_field
from app.models.user import ConnectorConfig

logger = get_logger(__name__)

EMAIL_CONNECTOR_PLATFORM = "email_smtp"


@dataclass
class SMTPConfig:
    host: str
    port: int
    user: str
    password: str
    from_email: str
    use_tls: bool = True
    source: str = "env"  # "user" | "env"


def resolve_smtp_config(db: Optional[Session] = None, user_id: Optional[str] = None) -> Optional[SMTPConfig]:
    """Resolve personal user SMTP config first, falling back to global environment SMTP_* settings."""
    if db is not None and user_id:
        rec = (
            db.query(ConnectorConfig)
            .filter(
                ConnectorConfig.user_id == user_id,
                ConnectorConfig.platform == EMAIL_CONNECTOR_PLATFORM,
                ConnectorConfig.is_enabled.is_(True),
            )
            .first()
        )
        if rec is not None:
            cfg = rec.config_json or {}
            host = str(cfg.get("smtp_host") or "").strip()
            from_email = str(cfg.get("from_email") or cfg.get("smtp_user") or "").strip()
            password = decrypt_field(rec.encrypted_credential) or "" if rec.encrypted_credential else ""
            if host and from_email:
                return SMTPConfig(
                    host=host,
                    port=int(cfg.get("smtp_port") or 587),
                    user=str(cfg.get("smtp_user") or from_email).strip(),
                    password=password,
                    from_email=from_email,
                    use_tls=bool(cfg.get("use_tls", True)),
                    source="user",
                )

    settings = get_settings()
    if settings.smtp_host and settings.smtp_from_email:
        return SMTPConfig(
            host=settings.smtp_host,
            port=settings.smtp_port,
            user=settings.smtp_user,
            password=settings.smtp_password,
            from_email=settings.smtp_from_email,
            use_tls=settings.smtp_use_tls,
            source="env",
        )
    return None


def is_smtp_configured(db: Optional[Session] = None, user_id: Optional[str] = None) -> bool:
    return resolve_smtp_config(db=db, user_id=user_id) is not None


def send_email_detailed(
    *,
    to_email: str,
    subject: str,
    body: str,
    html_body: Optional[str] = None,
    smtp_config: Optional[SMTPConfig] = None,
    attachments: Optional[list[tuple[str, bytes, str]]] = None,
    reply_to: Optional[str] = None,
    prefix_app_name: bool = False,
) -> tuple[bool, Optional[str]]:
    """Send a personal or notification email via SMTP with optional HTML body and attachments.

    `attachments`: list of (filename, content_bytes, mime_type).
    Returns (success, error_message). Never logs passwords or token contents.
    """
    cfg = smtp_config or resolve_smtp_config()
    if cfg is None:
        return False, "No SMTP email account is configured. Add your Gmail App Password / SMTP details in Settings."
    if not to_email or "@" not in to_email:
        return False, "A valid recipient email address is required."

    settings = get_settings()
    msg = EmailMessage()
    msg["Subject"] = f"[{settings.app_name}] {subject}" if prefix_app_name else subject
    msg["From"] = cfg.from_email
    msg["To"] = to_email.strip()
    if reply_to and "@" in reply_to:
        msg["Reply-To"] = reply_to.strip()
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    for filename, content, mime_type in attachments or []:
        maintype, subtype = (mime_type.split("/", 1) if "/" in mime_type else ("application", "octet-stream"))
        msg.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)

    try:
        if cfg.port == 465 and not cfg.use_tls:
            with smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=20) as server:
                if cfg.user and cfg.password:
                    server.login(cfg.user, cfg.password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg.host, cfg.port, timeout=20) as server:
                if cfg.use_tls:
                    server.starttls()
                if cfg.user and cfg.password:
                    server.login(cfg.user, cfg.password)
                server.send_message(msg)
        return True, None
    except smtplib.SMTPAuthenticationError:
        return (
            False,
            "SMTP authentication failed. For Gmail, enable 2-Step Verification and use a 16-character App Password (not your regular password).",
        )
    except Exception as exc:
        summary = safe_error_summary(exc)
        logger.warning("SMTP send failed: %s", summary)
        return False, f"Email delivery failed ({summary['error_type']}): {summary['message']}"


def send_email_notification(
    *,
    to_email: str,
    subject: str,
    body: str,
    db: Optional[Session] = None,
    user_id: Optional[str] = None,
) -> bool:
    """Backwards-compatible notification helper. Never raises."""
    cfg = resolve_smtp_config(db=db, user_id=user_id)
    if cfg is None:
        return False
    sent, _err = send_email_detailed(
        to_email=to_email,
        subject=subject,
        body=body,
        smtp_config=cfg,
        prefix_app_name=True,
    )
    return sent
