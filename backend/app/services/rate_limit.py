"""Per-IP request limits for endpoints that send email or create accounts (Phase 6 hardening).

Every request is counted, including ones for unknown emails, so the count does not reveal accounts.
"""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.errors import DomainError
from app.models import RateEvent
from app.services.auth import now

RATE_WINDOW = timedelta(hours=1)
FORGOT_LIMIT_PER_IP = 20
INVITE_LIMIT_PER_IP = 60
RATE_LIMITED_MESSAGE = "Too many requests. Try again later."


def check_ip_limit(db: DbSession, scope: str, ip: str, limit: int) -> None:
    """Count this request for the IP in this scope. Raise 429 when the IP is over the limit in the last hour."""
    since = now() - RATE_WINDOW
    recent = db.scalar(
        select(func.count(RateEvent.id)).where(
            RateEvent.scope == scope, RateEvent.ip == ip, RateEvent.created_at >= since
        )
    )
    if recent >= limit:
        raise DomainError(429, RATE_LIMITED_MESSAGE)
    db.add(RateEvent(scope=scope, ip=ip, created_at=now()))
    db.commit()
