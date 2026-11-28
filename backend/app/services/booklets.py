"""Booklet rules: who may manage, PDF uploads, per-booklet access, and short-lived read links. No HTTP code here."""

import base64
import hashlib
import hmac
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.adapters.storage import FileStorage
from app.config import cached_settings
from app.errors import DomainError
from app.models import AccessGrant, Booklet, BookletStaff, BookletUnit, User

LINK_SECONDS = 300
GRANT_REASONS = {"paid", "free_tech_issue", "manual"}
PDF_TYPE = "application/pdf"
PDF_SIGNATURE = b"%PDF"


def now() -> datetime:
    """The clock used for read-link expiry. Tests replace it."""
    return datetime.now(UTC)


# --- who may manage ---


def can_manage_booklet(db: DbSession, user: User, booklet: Booklet) -> bool:
    """Admins, the booklet's owner, and assistants assigned to the booklet may manage it."""
    if user.role == "admin" or booklet.owner_id == user.id:
        return True
    if user.role == "assistant":
        return (
            db.scalar(
                select(BookletStaff.id).where(
                    BookletStaff.booklet_id == booklet.id,
                    BookletStaff.user_id == user.id,
                )
            )
            is not None
        )
    return False


def booklet_for_manage(db: DbSession, user: User, booklet_id: int) -> Booklet:
    booklet = db.get(Booklet, booklet_id)
    if booklet is None:
        raise DomainError(404, "Booklet not found")
    if not can_manage_booklet(db, user, booklet):
        raise DomainError(403, "You do not have permission to change this booklet")
    return booklet


def unit_for_booklet(db: DbSession, booklet: Booklet, unit_id: int) -> BookletUnit:
    unit = db.get(BookletUnit, unit_id)
    if unit is None or unit.booklet_id != booklet.id:
        raise DomainError(404, "Unit not found")
    return unit


# --- JSON shapes (file keys never leave the server) ---


def units_of(db: DbSession, booklet_id: int) -> list[BookletUnit]:
    return list(
        db.scalars(
            select(BookletUnit)
            .where(BookletUnit.booklet_id == booklet_id)
            .order_by(BookletUnit.position, BookletUnit.id)
        )
    )


def unit_json(unit: BookletUnit) -> dict:
    return {
        "id": unit.id,
        "title": unit.title,
        "position": unit.position,
        "has_file": unit.file_key is not None,
    }


def booklet_json(db: DbSession, booklet: Booklet) -> dict:
    return {
        "id": booklet.id,
        "title": booklet.title,
        "description": booklet.description,
        "status": booklet.status,
        "owner_id": booklet.owner_id,
        "units": [unit_json(unit) for unit in units_of(db, booklet.id)],
    }


def catalog_json(db: DbSession, booklet: Booklet) -> dict:
    return {
        "id": booklet.id,
        "title": booklet.title,
        "description": booklet.description,
        "units": [
            {"id": unit.id, "title": unit.title, "position": unit.position}
            for unit in units_of(db, booklet.id)
        ],
    }


# --- authoring ---


def create_booklet(db: DbSession, owner: User, title: str, description: str) -> Booklet:
    if not title.strip():
        raise DomainError(422, "Title is required")
    booklet = Booklet(
        title=title.strip(),
        description=description,
        owner_id=owner.id,
        status="draft",
        created_at=now(),
    )
    db.add(booklet)
    db.commit()
    return booklet


def add_unit(db: DbSession, booklet: Booklet, title: str, position: int) -> BookletUnit:
    if not title.strip():
        raise DomainError(422, "Unit title is required")
    unit = BookletUnit(
        booklet_id=booklet.id, title=title.strip(), position=position, file_key=None
    )
    db.add(unit)
    db.commit()
    return unit


def publish_booklet(db: DbSession, booklet: Booklet) -> Booklet:
    has_file = any(unit.file_key for unit in units_of(db, booklet.id))
    if not has_file:
        raise DomainError(422, "Upload at least one unit file before publishing")
    booklet.status = "published"
    booklet.published_at = now()
    db.commit()
    return booklet


def add_staff(db: DbSession, booklet: Booklet, user_id: int) -> None:
    user = db.get(User, user_id)
    if user is None or user.role != "assistant":
        raise DomainError(422, "Only assistant accounts can be added as staff")
    exists = db.scalar(
        select(BookletStaff.id).where(
            BookletStaff.booklet_id == booklet.id, BookletStaff.user_id == user_id
        )
    )
    if exists is None:
        db.add(BookletStaff(booklet_id=booklet.id, user_id=user_id))
        db.commit()


# --- PDF upload ---


def upload_unit_file(
    db: DbSession,
    storage: FileStorage,
    user: User,
    booklet_id: int,
    unit_id: int,
    data: bytes,
    content_type: str | None,
) -> BookletUnit:
    booklet = booklet_for_manage(db, user, booklet_id)
    unit = unit_for_booklet(db, booklet, unit_id)
    if len(data) > cached_settings().booklet_max_bytes:
        raise DomainError(413, "File is too large")
    if content_type != PDF_TYPE or not data.startswith(PDF_SIGNATURE):
        raise DomainError(415, "Only PDF files are allowed")
    key = f"booklets/{booklet.id}/units/{unit.id}-{uuid.uuid4().hex}.pdf"
    storage.save(key, data)
    unit.file_key = key
    db.commit()
    return unit


# --- access ---


def _active_grant(db: DbSession, user_id: int, booklet_id: int) -> AccessGrant | None:
    return db.scalar(
        select(AccessGrant).where(
            AccessGrant.user_id == user_id,
            AccessGrant.booklet_id == booklet_id,
            AccessGrant.revoked_at.is_(None),
        )
    )


def has_booklet_access(db: DbSession, user: User, booklet: Booklet) -> bool:
    """Managers always can read. Everyone else needs an active grant for this booklet."""
    if can_manage_booklet(db, user, booklet):
        return True
    return _active_grant(db, user.id, booklet.id) is not None


def grant_access(
    db: DbSession, granter: User, booklet: Booklet, student_id: int, reason: str
) -> AccessGrant:
    if reason not in GRANT_REASONS:
        raise DomainError(422, "Reason must be paid, free_tech_issue, or manual")
    student = db.get(User, student_id)
    if student is None or student.role != "student":
        raise DomainError(422, "Access can only be granted to student accounts")
    if _active_grant(db, student_id, booklet.id) is not None:
        raise DomainError(409, "This student already has access to this booklet")
    grant = AccessGrant(
        user_id=student_id,
        booklet_id=booklet.id,
        session_id=None,
        reason=reason,
        granted_by_id=granter.id,
        granted_at=now(),
        expires_at=None,
    )
    db.add(grant)
    db.commit()
    return grant


def revoke_access(db: DbSession, booklet: Booklet, student_id: int) -> None:
    grant = _active_grant(db, student_id, booklet.id)
    if grant is None:
        raise DomainError(404, "This student has no access to revoke")
    grant.revoked_at = now()
    db.commit()


def granted_booklets(db: DbSession, user: User) -> list[Booklet]:
    return list(
        db.scalars(
            select(Booklet)
            .join(AccessGrant, AccessGrant.booklet_id == Booklet.id)
            .where(AccessGrant.user_id == user.id, AccessGrant.revoked_at.is_(None))
            .order_by(Booklet.id)
        ).unique()
    )


def manageable_booklets(db: DbSession, user: User) -> list[Booklet]:
    query = select(Booklet).order_by(Booklet.id)
    if user.role != "admin":
        assigned = select(BookletStaff.booklet_id).where(
            BookletStaff.user_id == user.id
        )
        query = query.where((Booklet.owner_id == user.id) | Booklet.id.in_(assigned))
    return list(db.scalars(query))


def published_booklets(db: DbSession) -> list[Booklet]:
    return list(
        db.scalars(
            select(Booklet)
            .where(Booklet.status == "published")
            .order_by(Booklet.published_at, Booklet.id)
        )
    )


# --- short-lived read links ---


def _signing_key() -> bytes:
    return hashlib.sha256(
        ("booklet-read-link|" + cached_settings().checkin_secret).encode()
    ).digest()


def _sign(payload: str) -> str:
    return hmac.new(_signing_key(), payload.encode(), hashlib.sha256).hexdigest()


def make_read_token(
    user_id: int, booklet_id: int, unit_id: int, expires: datetime
) -> str:
    """A token that only works for this user, this booklet and unit, until the expiry time."""
    payload = f"{user_id}:{booklet_id}:{unit_id}:{int(expires.timestamp())}"
    encoded = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")
    return f"{encoded}.{_sign(payload)}"


def _read_token(token: str) -> tuple[int, int, int, int]:
    """Check the signature and return (user_id, booklet_id, unit_id, expires_unix). Raises 403 on any problem."""
    try:
        encoded, signature = token.split(".", 1)
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = base64.urlsafe_b64decode(padded.encode()).decode()
        user_id, booklet_id, unit_id, expires_unix = (
            int(p) for p in payload.split(":")
        )
    except (ValueError, UnicodeDecodeError):
        raise DomainError(403, "This link is not valid") from None
    if not hmac.compare_digest(signature, _sign(payload)):
        raise DomainError(403, "This link is not valid")
    return user_id, booklet_id, unit_id, expires_unix


def read_link(db: DbSession, user: User, booklet_id: int, unit_id: int) -> dict:
    booklet = db.get(Booklet, booklet_id)
    if booklet is None:
        raise DomainError(404, "Booklet not found")
    if not has_booklet_access(db, user, booklet):
        raise DomainError(403, "You do not have access to this booklet")
    unit = unit_for_booklet(db, booklet, unit_id)
    if unit.file_key is None:
        raise DomainError(404, "This unit has no file yet")
    expires = now() + timedelta(seconds=LINK_SECONDS)
    token = make_read_token(user.id, booklet.id, unit.id, expires)
    return {
        "url": f"/booklets/{booklet.id}/units/{unit.id}/view/{token}",
        "expires_in": LINK_SECONDS,
    }


def read_unit_bytes(
    db: DbSession,
    storage: FileStorage,
    user: User,
    booklet_id: int,
    unit_id: int,
    token: str,
) -> bytes:
    """Return the PDF bytes if the token is valid, unexpired, for this user and unit, and access still holds."""
    token_user, token_booklet, token_unit, expires_unix = _read_token(token)
    if token_user != user.id or token_booklet != booklet_id or token_unit != unit_id:
        raise DomainError(403, "This link is not valid")
    if now().timestamp() >= expires_unix:
        raise DomainError(403, "This link has expired. Open the booklet again.")
    booklet = db.get(Booklet, booklet_id)
    if booklet is None or not has_booklet_access(db, user, booklet):
        raise DomainError(403, "You do not have access to this booklet")
    unit = unit_for_booklet(db, booklet, unit_id)
    if unit.file_key is None:
        raise DomainError(404, "This unit has no file yet")
    return storage.read(unit.file_key)
