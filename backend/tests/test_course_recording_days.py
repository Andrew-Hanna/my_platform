"""Phase 5b: a course can set recording access days; sessions and grants fall back to it."""

from tests.conftest_phase2 import *
from tests.phase2_helpers import new_course, patch_with_csrf
from tests.phase3_helpers import (
    assert_about_days,
    grant_length,
    new_grant,
    new_live_course,
    new_session,
    set_platform_setting,
)


def _set_course_days(client, course_id, days):
    """PATCH the course's access_days. Returns the raw response."""
    return patch_with_csrf(client, f"/courses/{course_id}", {"access_days": days})


def _course_with_session(instructor_client):
    """A published course with one session. Returns (course, session)."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    return course, session


# --- the field on the course ---


def test_admin_sets_course_recording_days(admin_client, instructor_client):
    """Recording days: an admin PATCH sets access_days, and GET /courses/{id} returns it."""
    course = new_course(instructor_client)

    response = _set_course_days(admin_client, course["id"], 14)

    assert response.status_code == 200, response.text
    fetched = admin_client.get(f"/courses/{course['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["access_days"] == 14


def test_instructor_cannot_change_recording_days_on_their_own_course(
    instructor_client,
):
    """Recording days: the owner gets 403 "Only admins can change recording days" and the value stays null."""
    course = new_course(instructor_client)

    response = _set_course_days(instructor_client, course["id"], 14)

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "Only admins can change recording days"
    fetched = instructor_client.get(f"/courses/{course['id']}")
    assert fetched.json()["access_days"] is None


def test_zero_recording_days_is_422(admin_client, instructor_client):
    """Recording days: 0 is below the 1 to 365 range and returns 422 (a valid value must work first)."""
    course = new_course(instructor_client)
    assert _set_course_days(admin_client, course["id"], 14).status_code == 200

    response = _set_course_days(admin_client, course["id"], 0)

    assert response.status_code == 422, response.text


def test_recording_days_over_365_is_422(admin_client, instructor_client):
    """Recording days: 400 is above the 1 to 365 range and returns 422 (a valid value must work first)."""
    course = new_course(instructor_client)
    assert _set_course_days(admin_client, course["id"], 14).status_code == 200

    response = _set_course_days(admin_client, course["id"], 400)

    assert response.status_code == 422, response.text


def test_null_clears_course_recording_days(admin_client, instructor_client):
    """Recording days: sending null after a value clears it, so GET shows null again."""
    course = new_course(instructor_client)
    assert _set_course_days(admin_client, course["id"], 14).status_code == 200

    response = _set_course_days(admin_client, course["id"], None)

    assert response.status_code == 200, response.text
    assert admin_client.get(f"/courses/{course['id']}").json()["access_days"] is None


# --- the access rule: course, session, platform setting ---


def test_course_days_set_the_grant_length_when_the_session_has_none(
    admin_client, instructor_client, student, db_session
):
    """Access rule: course access_days 3, session access_days unset, so a grant lasts 3 days."""
    course, session = _course_with_session(instructor_client)
    assert _set_course_days(admin_client, course["id"], 3).status_code == 200

    new_grant(instructor_client, session["id"], student.id)

    assert_about_days(grant_length(db_session, student.id, session["id"]), 3)


def test_session_days_beat_the_course_days(
    admin_client, instructor_client, student, db_session
):
    """Access rule: session access_days 10 wins over course access_days 3, so a grant lasts 10 days."""
    course = new_live_course(instructor_client)
    assert _set_course_days(admin_client, course["id"], 3).status_code == 200
    session = new_session(instructor_client, course["id"], access_days=10)

    new_grant(instructor_client, session["id"], student.id)

    assert_about_days(grant_length(db_session, student.id, session["id"]), 10)


def test_clearing_course_days_falls_back_to_the_platform_setting(
    admin_client, instructor_client, student, db_session
):
    """Access rule: after course access_days is cleared (null), the platform setting of 10 days applies."""
    set_platform_setting(db_session, "recording_access_days", "10")
    course, session = _course_with_session(instructor_client)
    assert _set_course_days(admin_client, course["id"], 3).status_code == 200
    assert _set_course_days(admin_client, course["id"], None).status_code == 200

    new_grant(instructor_client, session["id"], student.id)

    assert_about_days(grant_length(db_session, student.id, session["id"]), 10)


def test_course_days_beat_the_platform_setting(
    admin_client, instructor_client, student, db_session
):
    """Access rule: course access_days 3 wins over the platform setting of 10 days."""
    set_platform_setting(db_session, "recording_access_days", "10")
    course, session = _course_with_session(instructor_client)
    assert _set_course_days(admin_client, course["id"], 3).status_code == 200

    new_grant(instructor_client, session["id"], student.id)

    assert_about_days(grant_length(db_session, student.id, session["id"]), 3)
