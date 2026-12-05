"""Tests for the SMTP email adapter, the sender choice from settings, and send failures (Phase 6, H6.1).

Written before the implementation. The SMTP server is replaced by a fake class, so no network is used.
"""

import smtplib
from typing import ClassVar

import pytest

from tests.helpers import DEFAULT_PASSWORD, post_with_csrf


class FakeSMTP:
    """Stands in for smtplib.SMTP and records what the adapter did."""

    instances: ClassVar[list["FakeSMTP"]] = []
    send_error: ClassVar[Exception | None] = None

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port
        self.calls: list = []
        self.sent: list = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        self.calls.append("starttls")

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def send_message(self, message):
        if FakeSMTP.send_error is not None:
            raise FakeSMTP.send_error
        self.sent.append(message)


@pytest.fixture
def fake_smtp(monkeypatch):
    """Patch smtplib.SMTP for one test and reset the recorded instances."""
    from app.adapters import email as email_module

    FakeSMTP.instances = []
    FakeSMTP.send_error = None
    monkeypatch.setattr(email_module.smtplib, "SMTP", FakeSMTP)
    return FakeSMTP


def make_sender(**overrides):
    from app.adapters.email import SmtpEmailSender

    options = {
        "host": "smtp.example.test",
        "port": 587,
        "username": "apikey",
        "password": "secret-value",
        "from_address": "LMS <no-reply@example.test>",
        "use_tls": True,
    }
    options.update(overrides)
    return SmtpEmailSender(**options)


def test_send_connects_to_configured_host_and_port(fake_smtp):
    """H6.1: the adapter connects to the host and port from settings."""
    make_sender(host="mail.example.test", port=2525).send(
        "ada@example.com", "Hi", "Body"
    )

    connection = fake_smtp.instances[0]
    assert connection.host == "mail.example.test"
    assert connection.port == 2525


def test_send_starts_tls_then_logs_in_when_credentials_are_set(fake_smtp):
    """H6.1: with TLS on and a username, the adapter upgrades the connection and logs in before sending."""
    make_sender().send("ada@example.com", "Hi", "Body")

    assert fake_smtp.instances[0].calls == [
        "starttls",
        ("login", "apikey", "secret-value"),
    ]


def test_send_skips_login_when_no_username_is_set(fake_smtp):
    """H6.1: a relay that needs no login gets no login call."""
    make_sender(username=None, password=None, use_tls=False).send(
        "ada@example.com", "Hi", "Body"
    )

    assert fake_smtp.instances[0].calls == []


def test_message_has_from_to_subject_and_body(fake_smtp):
    """H6.1: the message carries the sender, recipient, subject and body text."""
    make_sender().send("ada@example.com", "Your invite", "Open https://x.test/i/1")

    message = fake_smtp.instances[0].sent[0]
    assert message["From"] == "LMS <no-reply@example.test>"
    assert message["To"] == "ada@example.com"
    assert message["Subject"] == "Your invite"
    assert "Open https://x.test/i/1" in message.get_content()


def test_smtp_error_becomes_email_delivery_error(fake_smtp):
    """H6.1: a refused or failed send raises EmailDeliveryError (503 for the user), not a raw SMTP error."""
    from app.adapters.email import EmailDeliveryError
    from app.errors import DomainError

    fake_smtp.send_error = smtplib.SMTPException("relay refused")

    with pytest.raises(EmailDeliveryError) as caught:
        make_sender().send("ada@example.com", "Hi", "Body")

    assert isinstance(caught.value, DomainError)
    assert caught.value.status_code == 503
    assert caught.value.detail == (
        "We could not send the email. Please try again in a few minutes."
    )


def test_connection_error_becomes_email_delivery_error(fake_smtp):
    """H6.1: a connection that cannot be opened is also reported as EmailDeliveryError."""
    from app.adapters.email import EmailDeliveryError

    fake_smtp.send_error = OSError("connection refused")

    with pytest.raises(EmailDeliveryError):
        make_sender().send("ada@example.com", "Hi", "Body")


def test_newline_in_subject_is_rejected_so_headers_cannot_be_injected(fake_smtp):
    """H6.1: a subject with a line break is refused (no extra Bcc header can be added)."""
    with pytest.raises(ValueError):
        make_sender().send("ada@example.com", "Hi\r\nBcc: evil@example.test", "Body")

    assert not any(connection.sent for connection in fake_smtp.instances)


def test_settings_default_to_console_sender():
    """H6.1: with no email settings, the console sender is used (dev behaviour is unchanged)."""
    from app.adapters.email import ConsoleEmailSender, build_email_sender
    from app.config import Settings

    settings = Settings(database_url="postgresql://x", _env_file=None)

    assert settings.email_backend == "console"
    assert isinstance(build_email_sender(settings), ConsoleEmailSender)


def test_settings_select_smtp_sender_with_host_and_port():
    """H6.1: EMAIL_BACKEND=smtp builds an SMTP sender from the SMTP_* settings."""
    from app.adapters.email import SmtpEmailSender, build_email_sender
    from app.config import Settings

    settings = Settings(
        database_url="postgresql://x",
        email_backend="smtp",
        smtp_host="smtp.example.test",
        smtp_port=465,
        smtp_username="apikey",
        smtp_password="secret-value",
        email_from="LMS <no-reply@example.test>",
        _env_file=None,
    )

    sender = build_email_sender(settings)

    assert isinstance(sender, SmtpEmailSender)
    assert sender.host == "smtp.example.test"
    assert sender.port == 465


def test_smtp_backend_without_host_fails_at_startup():
    """H6.1: EMAIL_BACKEND=smtp with no SMTP_HOST is a configuration error, not a silent console fallback."""
    from app.adapters.email import build_email_sender
    from app.config import Settings

    settings = Settings(
        database_url="postgresql://x", email_backend="smtp", _env_file=None
    )

    with pytest.raises(ValueError, match="SMTP_HOST"):
        build_email_sender(settings)


def test_invite_returns_503_and_keeps_the_account_when_email_fails(
    make_user, db_session
):
    """H6.1: if the invite email cannot be sent, the teacher sees a clear 503 message; the invited account remains so it can be resent."""
    from fastapi.testclient import TestClient

    from app.adapters.email import EmailDeliveryError, get_email_sender
    from app.main import app
    from app.models import User
    from tests.helpers import login

    class FailingSender:
        def send(self, to, subject, body):
            raise EmailDeliveryError()

    teacher = make_user(role="instructor", email="teacher@example.com")
    app.dependency_overrides[get_email_sender] = lambda: FailingSender()
    client = TestClient(app)
    try:
        login(client, teacher.email)
        response = post_with_csrf(
            client,
            "/users/invite",
            json={"name": "Grace", "email": "grace@example.com"},
        )
    finally:
        app.dependency_overrides.clear()
        client.close()

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "We could not send the email. Please try again in a few minutes."
    )
    grace = db_session.query(User).filter_by(email="grace@example.com").one()
    assert grace.status == "invited"


def test_forgot_password_still_says_202_when_email_fails(make_user):
    """H6.1: a failed reset email must not change the answer, so the endpoint cannot reveal which emails exist."""
    from fastapi.testclient import TestClient

    from app.adapters.email import EmailDeliveryError, get_email_sender
    from app.main import app

    class FailingSender:
        def send(self, to, subject, body):
            raise EmailDeliveryError()

    make_user(email="ada@example.com", password=DEFAULT_PASSWORD)
    app.dependency_overrides[get_email_sender] = lambda: FailingSender()
    client = TestClient(app)
    try:
        known = post_with_csrf(
            client, "/auth/password/forgot", json={"email": "ada@example.com"}
        )
        unknown = post_with_csrf(
            client, "/auth/password/forgot", json={"email": "nobody@example.com"}
        )
    finally:
        app.dependency_overrides.clear()
        client.close()

    assert known.status_code == 202
    assert unknown.status_code == 202
    assert known.json() == unknown.json()
