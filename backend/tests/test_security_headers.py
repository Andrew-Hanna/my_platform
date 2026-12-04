"""Tests for security headers, the CORS allowlist, and secure cookie settings (Phase 6, H6.3).

Written before the implementation.
"""

import pytest

from tests.helpers import login


def test_every_response_has_the_basic_security_headers(client):
    """H6.3: nosniff, no framing, a strict referrer policy, and no powerful browser features."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in response.headers["Permissions-Policy"]
    assert "microphone=()" in response.headers["Permissions-Policy"]
    assert "geolocation=()" in response.headers["Permissions-Policy"]


def test_error_responses_also_get_the_security_headers(client):
    """H6.3: headers are added by middleware, so 404 and 403 responses have them too."""
    response = client.get("/no-such-page")

    assert response.status_code == 404
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"


def test_api_content_security_policy_blocks_everything(client):
    """H6.3: the JSON API loads nothing and can't be framed, so its CSP is the strictest one."""
    response = client.get("/health")

    policy = response.headers["Content-Security-Policy"]
    assert "default-src 'none'" in policy
    assert "frame-ancestors 'none'" in policy


def test_hsts_is_not_sent_when_cookies_are_not_secure(client):
    """H6.3: HSTS is only sent when the site is served over HTTPS (session_cookie_secure on)."""
    response = client.get("/health")

    assert "Strict-Transport-Security" not in response.headers


def test_hsts_is_sent_when_the_site_is_served_over_https(monkeypatch):
    """H6.3: with secure cookies on (production over HTTPS), HSTS is sent for a year, including subdomains."""
    from fastapi.testclient import TestClient

    from app import http_security
    from app.config import Settings
    from app.main import app

    secure = Settings(
        database_url="postgresql://x", session_cookie_secure=True, _env_file=None
    )
    monkeypatch.setattr(http_security, "cached_settings", lambda: secure)
    client = TestClient(app)

    response = client.get("/health")

    assert response.headers["Strict-Transport-Security"] == (
        "max-age=31536000; includeSubDomains"
    )


def test_cors_allows_the_configured_frontend_origin_with_credentials(client):
    """H6.3: the frontend origin from APP_BASE_URL is allowed, and cookies may be sent with the request."""
    response = client.get("/health", headers={"Origin": "http://localhost:5173"})

    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert response.headers["Access-Control-Allow-Credentials"] == "true"


def test_cors_does_not_allow_other_origins(client):
    """H6.3: an origin not on the allowlist gets no Access-Control-Allow-Origin header."""
    response = client.get("/health", headers={"Origin": "https://evil.example.test"})

    assert "Access-Control-Allow-Origin" not in response.headers


def test_cors_preflight_from_allowed_origin_allows_csrf_header(client):
    """H6.3: the preflight for a POST with the X-CSRF-Token header is accepted for the allowed origin."""
    response = client.options(
        "/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert "X-CSRF-Token" in response.headers["Access-Control-Allow-Headers"]


def test_cors_origins_can_never_be_a_wildcard():
    """H6.3: a wildcard origin with credentials is refused, so a bad CORS_ALLOWED_ORIGINS fails at startup."""
    from app.config import Settings
    from app.http_security import cors_origins

    settings = Settings(
        database_url="postgresql://x",
        cors_allowed_origins="*",
        _env_file=None,
    )

    with pytest.raises(ValueError, match="wildcard"):
        cors_origins(settings)


def test_cors_origins_default_to_the_app_base_url():
    """H6.3: with no CORS setting, the only allowed origin is APP_BASE_URL."""
    from app.config import Settings
    from app.http_security import cors_origins

    settings = Settings(
        database_url="postgresql://x",
        app_base_url="https://lms.example.test",
        _env_file=None,
    )

    assert cors_origins(settings) == ["https://lms.example.test"]


def test_cors_origins_accept_a_comma_separated_list():
    """H6.3: CORS_ALLOWED_ORIGINS takes several origins separated by commas."""
    from app.config import Settings
    from app.http_security import cors_origins

    settings = Settings(
        database_url="postgresql://x",
        cors_allowed_origins="https://lms.example.test, https://admin.example.test",
        _env_file=None,
    )

    assert cors_origins(settings) == [
        "https://lms.example.test",
        "https://admin.example.test",
    ]


def test_session_cookie_is_secure_when_settings_say_so(make_user, monkeypatch):
    """H6.3: with SESSION_COOKIE_SECURE on, the login cookie has the Secure flag (HTTPS only)."""
    from fastapi.testclient import TestClient

    from app.api import auth as auth_api
    from app.config import Settings
    from app.main import app

    make_user(email="ada@example.com")
    secure = Settings(
        database_url="postgresql://x", session_cookie_secure=True, _env_file=None
    )
    monkeypatch.setattr(auth_api, "cached_settings", lambda: secure)
    # Secure cookies are only sent back over HTTPS, so the client must use an https base URL.
    client = TestClient(app, base_url="https://testserver")

    response = login(client, "ada@example.com")

    assert response.status_code == 200
    set_cookie = response.headers["set-cookie"]
    assert "lms_session=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "Secure" in set_cookie
    assert "SameSite=lax" in set_cookie
