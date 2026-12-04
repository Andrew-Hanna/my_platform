"""Security headers and the CORS allowlist (Phase 6, H6.3).

The frontend normally calls the API through one origin (/api, forwarded by Vite in dev and by the
host's rewrite rules in production), so CORS is only needed when the API lives on another origin.
The allowlist is still set explicitly so that a wrong config cannot open the API to every site.
"""

from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from app.config import Settings, cached_settings

# The JSON API serves no pages and loads nothing, so the strictest policy is correct for every response.
API_CONTENT_SECURITY_POLICY = "default-src 'none'; frame-ancestors 'none'"
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=()"
HSTS_VALUE = "max-age=31536000; includeSubDomains"

CORS_METHODS = ["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"]
CORS_HEADERS = ["Content-Type", "X-CSRF-Token"]


def cors_origins(settings: Settings) -> list[str]:
    """The origins allowed to call the API with cookies. Defaults to APP_BASE_URL. A wildcard is refused."""
    raw = settings.cors_allowed_origins.strip()
    if not raw:
        return [settings.app_base_url.rstrip("/")]
    origins = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]
    if "*" in origins:
        raise ValueError(
            "CORS_ALLOWED_ORIGINS must not contain a wildcard (*) when cookies are used"
        )
    return origins


async def add_security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Add the standard security headers to every response, including errors."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = PERMISSIONS_POLICY
    response.headers["Content-Security-Policy"] = API_CONTENT_SECURITY_POLICY
    if cached_settings().session_cookie_secure:
        # Only sent when the site is served over HTTPS, so it never blocks plain-HTTP local development.
        response.headers["Strict-Transport-Security"] = HSTS_VALUE
    return response
