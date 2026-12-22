"""Opt-in Playwright helper strictly for permitted user-directed browser workflows.

IMPORTANT:
- Disabled by default (`PLAYWRIGHT_ENABLED=false`).
- Never solves or bypasses CAPTCHAs, login walls, rate limits, or anti-bot checks.
- If a CAPTCHA or authentication wall is detected, it immediately stops and returns
  a manual handoff result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_CAPTCHA_MARKERS = ("recaptcha", "hcaptcha", "cf-turnstile", "captcha", "verify you are human")


@dataclass
class BrowserWorkflowResult:
    completed: bool
    reason: str
    url: str
    manual_handoff_required: bool = True


def run_permitted_form_prefill(
    *,
    url: str,
    full_name: str,
    email: str,
    phone: Optional[str],
) -> BrowserWorkflowResult:
    """Safely open a user-directed form URL and prefill basic public fields when permitted."""
    settings = get_settings()
    if not settings.playwright_enabled:
        return BrowserWorkflowResult(
            completed=False,
            reason="Playwright workflow helper is disabled (set PLAYWRIGHT_ENABLED=true to enable).",
            url=url,
            manual_handoff_required=True,
        )

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return BrowserWorkflowResult(
            completed=False,
            reason="Playwright is not installed. Run `pip install playwright && playwright install chromium`.",
            url=url,
            manual_handoff_required=True,
        )

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=settings.playwright_headless)
            page = browser.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            html_lower = (page.content() or "").lower()

            if any(marker in html_lower for marker in _CAPTCHA_MARKERS):
                browser.close()
                return BrowserWorkflowResult(
                    completed=False,
                    reason="Anti-bot verification or CAPTCHA detected. Stopping immediately for manual user completion.",
                    url=url,
                    manual_handoff_required=True,
                )

            if page.locator("input[type='password']").count() > 0:
                browser.close()
                return BrowserWorkflowResult(
                    completed=False,
                    reason="Login wall detected. Complete authentication manually in your browser.",
                    url=url,
                    manual_handoff_required=True,
                )

            # Best-effort prefill of standard contact inputs only — never auto-submit.
            if page.locator("input[type='email']").count() > 0:
                page.locator("input[type='email']").first.fill(email)
            if full_name and page.locator("input[name*='name' i]").count() > 0:
                page.locator("input[name*='name' i]").first.fill(full_name)
            if phone and page.locator("input[type='tel']").count() > 0:
                page.locator("input[type='tel']").first.fill(phone)

            browser.close()
            return BrowserWorkflowResult(
                completed=False,
                reason="Standard contact fields checked. Final review and submit must be performed manually.",
                url=url,
                manual_handoff_required=True,
            )
    except Exception as exc:
        logger.warning("Permitted Playwright workflow stopped: %s", type(exc).__name__)
        return BrowserWorkflowResult(
            completed=False,
            reason=f"Browser workflow could not complete ({type(exc).__name__}). Use manual link.",
            url=url,
            manual_handoff_required=True,
        )
