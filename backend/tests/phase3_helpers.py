"""Helpers for the Phase 3 tests (live sessions, access, attendance, notes).

They build courses, sessions, grants and check-ins through the API, so each test reads like a user's steps.
Helpers named new_* assert success and return the JSON.
Helpers named post_*, patch_*, get_* and so on return the raw response, so a test can check a failure status.
Helpers that read or write rows directly use the database session passed in.
App code is imported only inside the functions that need it.
"""

from datetime import timedelta

from tests.helpers import post_with_csrf, utc_now
from tests.phase2_helpers import make_published_course, patch_with_csrf

ZOOM_JOIN_URL = "https://zoom.us/j/123456789"
ZOOM_RECORDING_URL = "https://zoom.us/rec/share/abc123"
DAY = timedelta(days=1)


def time_window(days=1, hours=1):
    """Return (starts_at, ends_at) as ISO strings, starting the given number of days from now."""
    starts = utc_now() + timedelta(days=days)
    return starts.isoformat(), (starts + timedelta(hours=hours)).isoformat()


def new_live_course(client, title="Intro to Python"):
    """A published course (so students can see its sessions). Returns the course JSON."""
    return make_published_course(client, title=title)


def session_body(**overrides):
    """A valid session body for POST /courses/{id}/sessions. Keyword arguments replace fields."""
    starts_at, ends_at = time_window()
    body = {"title": "Week 1 live class", "starts_at": starts_at, "ends_at": ends_at}
    body.update(overrides)
    return body


def post_session(client, course_id, **overrides):
    """POST a session to a course and return the raw response."""
    return post_with_csrf(
        client, f"/courses/{course_id}/sessions", json=session_body(**overrides)
    )


def new_session(client, course_id, **overrides):
    """Create a session and return its JSON. The test fails if the create does not return 201."""
    response = post_session(client, course_id, **overrides)
    assert response.status_code == 201, response.text
    return response.json()


def session_with_access_for(client, student, title="Intro to Python"):
    """A new course with one session that the student has been granted access to. Returns the session JSON."""
    course = new_live_course(client, title=title)
    session = new_session(client, course["id"])
    new_grant(client, session["id"], student.id)
    return session


def patch_session(client, session_id, **fields):
    """PATCH a session with the given fields. Returns the raw response."""
    return patch_with_csrf(client, f"/sessions/{session_id}", fields)


def get_session(client, session_id):
    """GET one session. Returns the raw response."""
    return client.get(f"/sessions/{session_id}")


def list_sessions(client, course_id):
    """GET the session list for a course. Returns the raw response."""
    return client.get(f"/courses/{course_id}/sessions")


def access_flags(client, course_id):
    """Return {session_id: has_access} for the caller, read from the session list."""
    response = list_sessions(client, course_id)
    assert response.status_code == 200, response.text
    return {item["id"]: item["has_access"] for item in response.json()}


def post_join_link_to_course(client, course_id, join_url):
    """Set one join link on every session of a course. Returns the raw response."""
    return post_with_csrf(
        client,
        f"/courses/{course_id}/sessions/join-link",
        json={"join_url": join_url},
    )


def post_grant(client, session_id, user_id, reason="paid"):
    """Grant a student access to a session. Returns the raw response."""
    return post_with_csrf(
        client,
        f"/sessions/{session_id}/access",
        json={"user_id": user_id, "reason": reason},
    )


def new_grant(client, session_id, user_id, reason="paid"):
    """Grant access and return the JSON. The test fails if the grant does not return 201."""
    response = post_grant(client, session_id, user_id, reason)
    assert response.status_code == 201, response.text
    return response.json()


def post_revoke(client, session_id, user_id):
    """Revoke a student's grant for a session. Returns the raw response."""
    return post_with_csrf(client, f"/sessions/{session_id}/access/{user_id}/revoke")


def get_join(client, session_id):
    """GET the join link for a session. Returns the raw response."""
    return client.get(f"/sessions/{session_id}/join")


def get_recording(client, session_id):
    """GET the recording link for a session. Returns the raw response."""
    return client.get(f"/sessions/{session_id}/recording")


def get_checkin_code_response(client, session_id):
    """GET the current check-in code for a session. Returns the raw response."""
    return client.get(f"/sessions/{session_id}/checkin-code")


def new_checkin_code(client, session_id):
    """Return the current 6-digit check-in code. The test fails if the request is not 200."""
    response = get_checkin_code_response(client, session_id)
    assert response.status_code == 200, response.text
    return response.json()["code"]


def post_checkin(client, session_id, code):
    """Submit a check-in code for a session. Returns the raw response."""
    return post_with_csrf(
        client, f"/sessions/{session_id}/checkin", json={"code": code}
    )


def post_manual_attendance(client, session_id, user_id):
    """Record manual attendance for a student. Returns the raw response."""
    return post_with_csrf(
        client, f"/sessions/{session_id}/attendance", json={"user_id": user_id}
    )


def get_attendance(client, session_id):
    """GET the attendance report for a session. Returns the raw response."""
    return client.get(f"/sessions/{session_id}/attendance")


def set_window(monkeypatch, number):
    """Fake the check-in window number so codes are predictable in a test."""
    monkeypatch.setattr("app.services.live.current_window", lambda: number)


def set_platform_setting(db_session, key, value):
    """Insert a row into the platform_settings table."""
    from app.models import PlatformSetting

    db_session.add(PlatformSetting(key=key, value=value))
    db_session.commit()


def session_row(db_session, session_id):
    """Load one LiveSession row with the latest committed data."""
    from app.models import LiveSession

    db_session.expire_all()
    return db_session.get(LiveSession, session_id)


def grant_row(db_session, user_id, session_id):
    """Load the newest AccessGrant row for a student and session."""
    from app.models import AccessGrant

    db_session.expire_all()
    return (
        db_session.query(AccessGrant)
        .filter_by(user_id=user_id, session_id=session_id)
        .order_by(AccessGrant.id.desc())
        .first()
    )


def expire_grant(db_session, user_id, session_id):
    """Move a grant's expires_at into the past, directly in the database."""
    grant = grant_row(db_session, user_id, session_id)
    grant.expires_at = utc_now() - DAY
    db_session.commit()


def grant_length(db_session, user_id, session_id):
    """Return expires_at minus granted_at for the newest grant."""
    grant = grant_row(db_session, user_id, session_id)
    return grant.expires_at - grant.granted_at


def assert_about_days(length, days):
    """Assert a duration is within one minute of the given number of days."""
    assert abs(length - timedelta(days=days)) < timedelta(minutes=1), (
        f"expected about {days} days, got {length}"
    )


def attendance_rows(db_session, session_id):
    """Return every Attendance row for a session."""
    from app.models import Attendance

    db_session.expire_all()
    return db_session.query(Attendance).filter_by(session_id=session_id).all()
