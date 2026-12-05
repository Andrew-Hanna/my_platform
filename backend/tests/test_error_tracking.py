"""Error tracking (Phase 6, H6.5): off without a DSN, on with one, and secrets are removed before sending.

Written before the implementation.
"""

from app.config import Settings


def settings_with(**overrides):
    return Settings(database_url="postgresql://x", _env_file=None, **overrides)


def test_no_dsn_means_error_tracking_stays_off(monkeypatch):
    """H6.5: without SENTRY_DSN nothing is initialised and nothing is sent."""
    from app import error_tracking

    calls = []
    monkeypatch.setattr(
        error_tracking.sentry_sdk, "init", lambda **kw: calls.append(kw)
    )

    assert error_tracking.configure_error_tracking(settings_with()) is False
    assert calls == []


def test_dsn_turns_on_error_tracking_with_the_environment_name(monkeypatch):
    """H6.5: with SENTRY_DSN set, Sentry is initialised with that DSN and the app environment, and personal data is not sent by default."""
    from app import error_tracking

    calls = []
    monkeypatch.setattr(
        error_tracking.sentry_sdk, "init", lambda **kw: calls.append(kw)
    )

    started = error_tracking.configure_error_tracking(
        settings_with(
            sentry_dsn="https://key@example.ingest.sentry.test/1", app_env="production"
        )
    )

    assert started is True
    assert calls[0]["dsn"] == "https://key@example.ingest.sentry.test/1"
    assert calls[0]["environment"] == "production"
    assert calls[0]["send_default_pii"] is False


def test_scrubber_removes_cookies_auth_headers_and_passwords():
    """H6.5: a report never carries session or CSRF cookies, authorisation headers, or password fields."""
    from app.error_tracking import scrub_event

    event = {
        "request": {
            "cookies": {"lms_session": "abc", "csrf_token": "def"},
            "headers": {
                "Cookie": "lms_session=abc",
                "Authorization": "Bearer x",
                "User-Agent": "test",
            },
            "data": {"email": "ada@example.com", "password": "correct-horse-1"},
        },
        "extra": {"new_password": "brand-new-pass-2", "note": "kept"},
    }

    cleaned = scrub_event(event, {})

    text = repr(cleaned)
    assert "abc" not in text
    assert "def" not in text
    assert "correct-horse-1" not in text
    assert "brand-new-pass-2" not in text
    assert "Bearer x" not in text
    assert cleaned["request"]["headers"]["User-Agent"] == "test"
    assert cleaned["extra"]["note"] == "kept"
