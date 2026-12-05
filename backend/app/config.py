"""Application settings, read from environment variables or a local .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# The .env file lives at the repository root, one level above backend/.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """All configuration the backend needs. Secrets come from the environment, never from code."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str
    app_env: str = "dev"
    # Where the frontend lives; invite and reset links are built from this.
    app_base_url: str = "http://localhost:5173"
    # Turn on in production so the session cookie is sent over HTTPS only.
    session_cookie_secure: bool = False
    # Folder where uploaded files (course covers, later booklets and essays) are kept.
    # Secret used to make rotating check-in codes. Set a real value in production.
    checkin_secret: str = "dev-only-change-me"
    media_dir: str = str(ENV_FILE.parent / "uploads")
    # Largest booklet PDF the teacher may upload for one unit.
    booklet_max_bytes: int = 20 * 1024 * 1024
    # Largest file a learner may upload as an essay answer.
    essay_max_bytes: int = 10 * 1024 * 1024
    # Email: "console" prints to the terminal (dev); "smtp" sends through SMTP_* below (production).
    email_backend: str = "console"
    email_from: str = "LMS <no-reply@localhost>"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True
    # File storage: "local" keeps files in media_dir (dev); "s3" uses an S3-compatible bucket (production).
    file_storage: str = "local"
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_region: str = "auto"
    # Comma-separated origins allowed to call the API with cookies. Empty means APP_BASE_URL only.
    cors_allowed_origins: str = ""
    # Sentry DSN for error reports. Empty means error tracking is off.
    sentry_dsn: str | None = None


def get_settings() -> Settings:
    """Return the settings for this process."""
    return Settings()


@lru_cache
def cached_settings() -> Settings:
    """Settings read once per process, for code that runs on every request."""
    return get_settings()
