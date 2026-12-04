"""Live sessions: links, access grants, rotating check-in codes, and attendance. No HTTP code here."""

import hashlib
import hmac
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.config import cached_settings
from app.errors import DomainError
from app.models import (
    AccessGrant,
    Attendance,
    Course,
    LiveSession,
    PlatformSetting,
    User,
)
from app.services.courses import can_manage

DEFAULT_ACCESS_DAYS = 7
CODE_WINDOW_SECONDS = 30
GRANT_REASONS = {"paid", "free_tech_issue", "manual"}
NO_ACCESS = "You do not have access to this session"


def now() -> datetime:
    return datetime.now(UTC)


def current_window() -> int:
    """The check-in window number. Codes change every 30 seconds. Tests replace this function."""
    return int(time.time() // CODE_WINDOW_SECONDS)


def checkin_code(session_id: int, window: int) -> str:
    """A six-digit code for one session and one window, made with a secret key."""
    message = f"{session_id}:{window}".encode()
    digest = hmac.new(
        cached_settings().checkin_secret.encode(), message, hashlib.sha256
    ).hexdigest()
    return f"{int(digest, 16) % 1_000_000:06d}"


def seconds_left() -> int:
    return CODE_WINDOW_SECONDS - int(time.time()) % CODE_WINDOW_SECONDS


def validate_zoom_url(url: str | None) -> str | None:
    """Only https links on zoom.us (or a subdomain of it) are accepted. None clears the link."""
    if url is None or url.strip() == "":
        return None
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (host == "zoom.us" or host.endswith(".zoom.us")):
        raise DomainError(422, "Join links must be https Zoom links")
    return url.strip()


def default_access_days(db: DbSession) -> int:
    """The admin's default recording access length, or 7 days when none is set."""
    setting = db.get(PlatformSetting, "recording_access_days")
    if setting is None:
        return DEFAULT_ACCESS_DAYS
    try:
        return int(setting.value)
    except ValueError:
        return DEFAULT_ACCESS_DAYS


def session_access_days(db: DbSession, session: LiveSession) -> int:
    """Session setting first, then the course setting, then the platform default."""
    if session.access_days:
        return session.access_days
    course = db.get(Course, session.course_id)
    if course is not None and course.access_days:
        return course.access_days
    return default_access_days(db)


def can_manage_session(db: DbSession, user: User, session: LiveSession) -> bool:
    course = db.get(Course, session.course_id)
    return course is not None and can_manage(db, user, course)


def has_access(db: DbSession, user: User | None, session: LiveSession) -> bool:
    """Staff who manage the course always have access. Students need a valid, unrevoked grant."""
    if user is None:
        return False
    if can_manage_session(db, user, session):
        return True
    grant = db.scalar(
        select(AccessGrant.id).where(
            AccessGrant.user_id == user.id,
            AccessGrant.session_id == session.id,
            AccessGrant.revoked_at.is_(None),
            AccessGrant.expires_at > now(),
        )
    )
    return grant is not None


def get_session_for_manage(db: DbSession, user: User, session_id: int) -> LiveSession:
    session = db.get(LiveSession, session_id)
    if session is None:
        raise DomainError(404, "Session not found")
    if not can_manage_session(db, user, session):
        raise DomainError(403, "You do not have permission to change this session")
    return session


def get_course_for_manage(db: DbSession, user: User, course_id: int) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        raise DomainError(404, "Course not found")
    if not can_manage(db, user, course):
        raise DomainError(403, "You do not have permission to change this course")
    return course


def check_times(starts_at: datetime, ends_at: datetime) -> None:
    if ends_at <= starts_at:
        raise DomainError(422, "The session must end after it starts")


def create_session(
    db: DbSession,
    course: Course,
    title: str,
    starts_at: datetime,
    ends_at: datetime,
    join_url: str | None,
    recording_url: str | None,
    access_days: int | None,
) -> LiveSession:
    if not title.strip():
        raise DomainError(422, "Title is required")
    check_times(starts_at, ends_at)
    session = LiveSession(
        course_id=course.id,
        title=title.strip(),
        starts_at=starts_at,
        ends_at=ends_at,
        join_url=validate_zoom_url(join_url),
        recording_url=validate_zoom_url(recording_url),
        notes="",
        access_days=access_days,
        created_at=now(),
    )
    db.add(session)
    db.commit()
    return session


def update_session(db: DbSession, session: LiveSession, changes: dict) -> LiveSession:
    if "join_url" in changes:
        changes["join_url"] = validate_zoom_url(changes["join_url"])
    if "recording_url" in changes:
        changes["recording_url"] = validate_zoom_url(changes["recording_url"])
    if "title" in changes:
        if not (changes["title"] or "").strip():
            raise DomainError(422, "Title is required")
        changes["title"] = changes["title"].strip()
    starts = changes.get("starts_at", session.starts_at)
    ends = changes.get("ends_at", session.ends_at)
    check_times(starts, ends)
    for field, value in changes.items():
        setattr(session, field, value)
    db.commit()
    return session


def set_join_link_for_course(db: DbSession, course: Course, join_url: str) -> int:
    """Put one join link on every session of the course."""
    link = validate_zoom_url(join_url)
    sessions = db.scalars(
        select(LiveSession).where(LiveSession.course_id == course.id)
    ).all()
    for session in sessions:
        session.join_url = link
    db.commit()
    return len(sessions)


def grant_access(
    db: DbSession, session: LiveSession, student_id: int, reason: str, granted_by: User
) -> AccessGrant:
    if reason not in GRANT_REASONS:
        raise DomainError(422, "Reason must be paid, free_tech_issue, or manual")
    student = db.get(User, student_id)
    if student is None or student.role != "student":
        raise DomainError(422, "Access can only be granted to student accounts")
    active = db.scalar(
        select(AccessGrant.id).where(
            AccessGrant.user_id == student_id,
            AccessGrant.session_id == session.id,
            AccessGrant.revoked_at.is_(None),
            AccessGrant.expires_at > now(),
        )
    )
    if active is not None:
        raise DomainError(409, "This student already has access to this session")
    granted = now()
    grant = AccessGrant(
        user_id=student_id,
        session_id=session.id,
        reason=reason,
        granted_by_id=granted_by.id,
        granted_at=granted,
        expires_at=granted + timedelta(days=session_access_days(db, session)),
    )
    db.add(grant)
    db.commit()
    return grant


def revoke_access(db: DbSession, session: LiveSession, student_id: int) -> None:
    grants = db.scalars(
        select(AccessGrant).where(
            AccessGrant.user_id == student_id,
            AccessGrant.session_id == session.id,
            AccessGrant.revoked_at.is_(None),
        )
    ).all()
    for grant in grants:
        grant.revoked_at = now()
    db.commit()


def checkin_with_code(
    db: DbSession, session: LiveSession, student: User, code: str
) -> bool:
    """Record a check-in. Returns False when the student already checked in."""
    if student.role != "student":
        raise DomainError(403, "Only students check in with a code")
    if not has_access(db, student, session):
        raise DomainError(403, NO_ACCESS)
    if code.strip() != checkin_code(session.id, current_window()):
        raise DomainError(
            400, "That code is not valid. Ask your teacher to show the current code."
        )
    return _record_attendance(db, session, student, "qr")


def manual_attendance(db: DbSession, session: LiveSession, student_id: int) -> bool:
    student = db.get(User, student_id)
    if student is None or student.role != "student":
        raise DomainError(422, "Attendance can only be recorded for student accounts")
    return _record_attendance(db, session, student, "manual")


def _record_attendance(
    db: DbSession, session: LiveSession, student: User, method: str
) -> bool:
    exists = db.scalar(
        select(Attendance.id).where(
            Attendance.session_id == session.id, Attendance.user_id == student.id
        )
    )
    if exists is not None:
        return False
    db.add(
        Attendance(
            session_id=session.id,
            user_id=student.id,
            method=method,
            checked_in_at=now(),
        )
    )
    db.commit()
    return True


def session_json(db: DbSession, session: LiveSession, viewer: User | None) -> dict:
    """Session details. Links are included only for managers; notes only for people with access."""
    allowed = has_access(db, viewer, session)
    managed = viewer is not None and can_manage_session(db, viewer, session)
    data = {
        "id": session.id,
        "course_id": session.course_id,
        "title": session.title,
        "starts_at": session.starts_at.isoformat(),
        "ends_at": session.ends_at.isoformat(),
        "access_days": session.access_days,
        "has_access": allowed,
    }
    if managed:
        data["join_url"] = session.join_url
        data["recording_url"] = session.recording_url
        data["notes"] = session.notes
    elif allowed:
        data["notes"] = session.notes
    return data
