"""Error tracking with Sentry (Phase 6, H6.5). Off unless SENTRY_DSN is set.

Reports never include cookies, authorisation headers, or password fields.
"""

from typing import Any

import sentry_sdk

from app.config import Settings

SENSITIVE_KEY_PARTS = ("password", "cookie", "authorization", "token", "secret")
REDACTED = "[redacted]"


def _is_sensitive(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in SENSITIVE_KEY_PARTS)


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: (REDACTED if _is_sensitive(str(key)) else _scrub(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    return value


def scrub_event(event: dict, hint: dict) -> dict:
    """Remove secrets from an event before it leaves the server."""
    return _scrub(event)


def configure_error_tracking(settings: Settings) -> bool:
    """Start Sentry when a DSN is configured. Returns True when it is on."""
    if not settings.sentry_dsn:
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        send_default_pii=False,
        before_send=scrub_event,
    )
    return True
