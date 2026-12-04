"""Email sending behind an interface.

Dev uses the console adapter. Production uses SMTP (H6.1): any provider that offers SMTP
works with it (Resend, Postmark, Mailgun, Amazon SES, or a mail server), chosen by settings.
"""

import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

from app.config import Settings, cached_settings
from app.errors import DomainError

EMAIL_FAILED_MESSAGE = "We could not send the email. Please try again in a few minutes."


class EmailDeliveryError(DomainError):
    """The provider refused the email or could not be reached. The user sees a 503 with a plain message."""

    def __init__(self) -> None:
        super().__init__(503, EMAIL_FAILED_MESSAGE)


class EmailSender(Protocol):
    """Anything that can send an email."""

    def send(self, to: str, subject: str, body: str) -> None: ...


class ConsoleEmailSender:
    """Prints emails to the terminal and keeps them in an outbox list (used by tests and in dev)."""

    def __init__(self) -> None:
        self.outbox: list[dict[str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.outbox.append({"to": to, "subject": subject, "body": body})
        print(f"--- email to {to}: {subject}\n{body}")


class SmtpEmailSender:
    """Sends email through an SMTP server, upgrading to TLS first when use_tls is on."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str | None,
        password: str | None,
        from_address: str,
        use_tls: bool = True,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.from_address = from_address
        self.use_tls = use_tls

    def send(self, to: str, subject: str, body: str) -> None:
        # Building the message first means a bad header (for example a line break in the subject)
        # raises ValueError before any connection is opened.
        message = EmailMessage()
        message["From"] = self.from_address
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        try:
            with smtplib.SMTP(self.host, self.port, timeout=15) as connection:
                if self.use_tls:
                    connection.starttls(context=ssl.create_default_context())
                if self.username:
                    connection.login(self.username, self.password or "")
                connection.send_message(message)
        except (smtplib.SMTPException, OSError) as error:
            # Keep the provider's detail in the server log, not in the user's response.
            print(f"SMTP send failed to {self.host}:{self.port}: {error}")
            raise EmailDeliveryError() from error


def build_email_sender(settings: Settings) -> EmailSender:
    """Pick the sender the settings describe. A missing SMTP host is a startup error, not a silent fallback."""
    if settings.email_backend == "console":
        return ConsoleEmailSender()
    if settings.email_backend == "smtp":
        if not settings.smtp_host:
            raise ValueError("EMAIL_BACKEND=smtp needs SMTP_HOST to be set")
        return SmtpEmailSender(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password,
            from_address=settings.email_from,
            use_tls=settings.smtp_use_tls,
        )
    raise ValueError(f"Unknown EMAIL_BACKEND: {settings.email_backend}")


_default_sender: EmailSender | None = None


def get_email_sender() -> EmailSender:
    """FastAPI dependency that returns the sender for this process. Tests replace it with an override."""
    global _default_sender
    if _default_sender is None:
        _default_sender = build_email_sender(cached_settings())
    return _default_sender
