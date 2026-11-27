"""Live sessions: schedule, Zoom links, recordings, access grants, check-in codes, and attendance."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.deps import csrf_protect, current_user, get_db, optional_user, require_role
from app.errors import DomainError
from app.models import AccessGrant, Attendance, Course, LiveSession, User
from app.schemas import (
    AttendanceIn,
    CheckinIn,
    GrantIn,
    JoinLinkIn,
    SessionIn,
    SessionPatch,
)
from app.services import live as svc
from app.services.courses import can_manage

router = APIRouter(dependencies=[Depends(csrf_protect)])
MANAGERS = ("instructor", "assistant", "admin")


def _session_or_404(db: DbSession, session_id: int) -> LiveSession:
    session = db.get(LiveSession, session_id)
    if session is None:
        raise DomainError(404, "Session not found")
    return session


def _course_visible(db: DbSession, viewer: User | None, course: Course) -> bool:
    return course.status == "published" or (
        viewer is not None and can_manage(db, viewer, course)
    )


@router.post("/courses/{course_id}/sessions", status_code=201)
def create_session(
    course_id: int,
    body: SessionIn,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Schedule a live session with optional Zoom join and recording links."""
    course = svc.get_course_for_manage(db, user, course_id)
    session = svc.create_session(
        db,
        course,
        body.title,
        body.starts_at,
        body.ends_at,
        body.join_url,
        body.recording_url,
        body.access_days,
    )
    return svc.session_json(db, session, user)


@router.get("/courses/{course_id}/sessions")
def list_sessions(
    course_id: int,
    viewer: User | None = Depends(optional_user),
    db: DbSession = Depends(get_db),
) -> list[dict]:
    """Sessions of a visible course, in time order. Links never appear for students."""
    course = db.get(Course, course_id)
    if course is None or not _course_visible(db, viewer, course):
        raise DomainError(404, "Course not found")
    sessions = db.scalars(
        select(LiveSession)
        .where(LiveSession.course_id == course_id)
        .order_by(LiveSession.starts_at)
    ).all()
    return [svc.session_json(db, s, viewer) for s in sessions]


@router.post("/courses/{course_id}/sessions/join-link")
def set_join_link_for_all(
    course_id: int,
    body: JoinLinkIn,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Use one Zoom join link for every session of the course."""
    course = svc.get_course_for_manage(db, user, course_id)
    return {"updated": svc.set_join_link_for_course(db, course, body.join_url)}


@router.get("/sessions/{session_id}")
def get_session(
    session_id: int,
    viewer: User | None = Depends(optional_user),
    db: DbSession = Depends(get_db),
) -> dict:
    """Session details, with notes for people who have access. Students without access get 403."""
    session = _session_or_404(db, session_id)
    if not svc.has_access(db, viewer, session):
        raise DomainError(403, svc.NO_ACCESS)
    return svc.session_json(db, session, viewer)


@router.patch("/sessions/{session_id}")
def patch_session(
    session_id: int,
    body: SessionPatch,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Change a session's details, links, access length, or notes."""
    session = svc.get_session_for_manage(db, user, session_id)
    session = svc.update_session(db, session, body.model_dump(exclude_unset=True))
    return svc.session_json(db, session, user)


@router.get("/sessions/{session_id}/join")
def join_link(
    session_id: int,
    viewer: User | None = Depends(current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    """The Zoom join link, given only when the caller has access. Fetched on click, never shown in page text."""
    session = _session_or_404(db, session_id)
    if not svc.has_access(db, viewer, session):
        raise DomainError(403, svc.NO_ACCESS)
    if not session.join_url:
        raise DomainError(404, "No join link set yet")
    return {"url": session.join_url}


@router.get("/sessions/{session_id}/recording")
def recording_link(
    session_id: int,
    viewer: User | None = Depends(current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    """The recording link, given only while the caller's access is valid."""
    session = _session_or_404(db, session_id)
    if not svc.has_access(db, viewer, session):
        raise DomainError(403, svc.NO_ACCESS)
    if not session.recording_url:
        raise DomainError(404, "No recording yet")
    return {"url": session.recording_url}


@router.post("/sessions/{session_id}/access", status_code=201)
def grant(
    session_id: int,
    body: GrantIn,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Give one student access to one session for the access period."""
    session = svc.get_session_for_manage(db, user, session_id)
    record = svc.grant_access(db, session, body.user_id, body.reason, user)
    return {
        "id": record.id,
        "user_id": record.user_id,
        "expires_at": record.expires_at.isoformat(),
    }


@router.post("/sessions/{session_id}/access/{student_id}/revoke", status_code=204)
def revoke(
    session_id: int,
    student_id: int,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> Response:
    """Take a student's access away at once."""
    session = svc.get_session_for_manage(db, user, session_id)
    svc.revoke_access(db, session, student_id)
    return Response(status_code=204)


@router.get("/sessions/{session_id}/access")
def list_access(
    session_id: int,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> list[dict]:
    """Everyone who has or had access to this session."""
    session = svc.get_session_for_manage(db, user, session_id)
    rows = db.execute(
        select(AccessGrant, User.name)
        .join(User, User.id == AccessGrant.user_id)
        .where(AccessGrant.session_id == session.id)
        .order_by(AccessGrant.granted_at)
    ).all()
    return [
        {
            "user_id": grant_row.user_id,
            "name": name,
            "reason": grant_row.reason,
            "granted_at": grant_row.granted_at.isoformat(),
            "expires_at": grant_row.expires_at.isoformat(),
            "revoked": grant_row.revoked_at is not None,
        }
        for grant_row, name in rows
    ]


@router.get("/sessions/{session_id}/checkin-code")
def checkin_code(
    session_id: int,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """The code students scan or type to check in. It changes every 30 seconds."""
    session = svc.get_session_for_manage(db, user, session_id)
    return {
        "code": svc.checkin_code(session.id, svc.current_window()),
        "seconds_left": svc.seconds_left(),
    }


@router.post("/sessions/{session_id}/checkin")
def checkin(
    session_id: int,
    body: CheckinIn,
    response: Response,
    user: User = Depends(current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    """Check the logged-in student in with the current code."""
    session = _session_or_404(db, session_id)
    recorded = svc.checkin_with_code(db, session, user, body.code)
    if recorded:
        response.status_code = 201
        return {"checked_in": True}
    return {"checked_in": False, "detail": "Already checked in"}


@router.post("/sessions/{session_id}/attendance")
def manual_attendance(
    session_id: int,
    body: AttendanceIn,
    response: Response,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Mark a student present by hand (for students who cannot scan)."""
    session = svc.get_session_for_manage(db, user, session_id)
    recorded = svc.manual_attendance(db, session, body.user_id)
    if recorded:
        response.status_code = 201
        return {"checked_in": True}
    return {"checked_in": False, "detail": "Already checked in"}


@router.get("/sessions/{session_id}/attendance")
def attendance_report(
    session_id: int,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> list[dict]:
    """Who checked in, when, and how."""
    session = svc.get_session_for_manage(db, user, session_id)
    rows = db.execute(
        select(Attendance, User.name)
        .join(User, User.id == Attendance.user_id)
        .where(Attendance.session_id == session.id)
        .order_by(Attendance.checked_in_at)
    ).all()
    return [
        {
            "user_id": row.user_id,
            "name": name,
            "checked_in_at": row.checked_in_at.isoformat(),
            "method": row.method,
        }
        for row, name in rows
    ]
