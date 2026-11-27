"""Tests for grants, the access rule, recording links and the platform default (L3.4, L3.5, L3.6, L3.7, K1, LIVE-4, LIVE-5, LIVE-6)."""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.conftest_phase2 import *
from tests.phase2_helpers import logged_in_client, post_staff
from tests.phase3_helpers import (
    ZOOM_RECORDING_URL,
    access_flags,
    assert_about_days,
    expire_grant,
    get_recording,
    grant_length,
    grant_row,
    new_grant,
    new_live_course,
    new_session,
    patch_session,
    post_grant,
    post_revoke,
    set_platform_setting,
)


def _session_with_recording(instructor_client, **overrides):
    """A course with one session that has a recording link. Returns (course, session)."""
    course = new_live_course(instructor_client)
    session = new_session(
        instructor_client, course["id"], recording_url=ZOOM_RECORDING_URL, **overrides
    )
    return course, session


# --- L3.4: grant and revoke ---


def test_grant_is_stored_with_the_instructor_who_granted_it(
    instructor_client, instructor, student, db_session
):
    """L3.4: the grant row records who granted it, the reason, and no revoke time."""
    _, session = _session_with_recording(instructor_client)

    new_grant(instructor_client, session["id"], student.id, reason="paid")

    row = grant_row(db_session, student.id, session["id"])
    assert row.granted_by_id == instructor.id
    assert row.reason == "paid"
    assert row.revoked_at is None
    assert row.expires_at > row.granted_at


def test_grant_rejects_a_reason_outside_the_list(instructor_client, student):
    """L3.4: a reason other than paid, free_tech_issue or manual returns 422."""
    _, session = _session_with_recording(instructor_client)

    response = post_grant(instructor_client, session["id"], student.id, reason="gift")

    assert response.status_code == 422, response.text


def test_grant_to_a_non_student_is_rejected(instructor_client, assistant):
    """L3.4: a grant can only go to a student (422 for an assistant)."""
    _, session = _session_with_recording(instructor_client)

    response = post_grant(instructor_client, session["id"], assistant.id)

    assert response.status_code == 422, response.text


def test_second_active_grant_for_the_same_student_is_a_conflict(
    instructor_client, student
):
    """L3.4: a second active grant for the same student and session returns 409."""
    _, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)

    response = post_grant(instructor_client, session["id"], student.id)

    assert response.status_code == 409, response.text


def test_new_grant_is_allowed_after_the_old_one_is_revoked(instructor_client, student):
    """L3.4: once a grant is revoked, the student can be granted again."""
    _, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)
    assert post_revoke(instructor_client, session["id"], student.id).status_code == 204

    response = post_grant(instructor_client, session["id"], student.id)

    assert response.status_code == 201, response.text


def test_revoke_returns_204_and_marks_the_grant_revoked(
    instructor_client, student, db_session
):
    """L3.4: revoke returns 204 and sets revoked_at on the grant."""
    _, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)

    response = post_revoke(instructor_client, session["id"], student.id)

    assert response.status_code == 204, response.text
    assert grant_row(db_session, student.id, session["id"]).revoked_at is not None


def test_student_cannot_grant_access(instructor_client, student_client, student):
    """L3.4: a student gets 403 when granting access."""
    _, session = _session_with_recording(instructor_client)

    response = post_grant(student_client, session["id"], student.id)

    assert response.status_code == 403, response.text


def test_student_cannot_revoke_access(instructor_client, student_client, student):
    """L3.4: a student gets 403 when revoking access."""
    _, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)

    response = post_revoke(student_client, session["id"], student.id)

    assert response.status_code == 403, response.text


def test_access_list_shows_grants_to_managers(instructor_client, student):
    """L3.4: GET /sessions/{id}/access lists each grant with name, reason and revoked flag."""
    _, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id, reason="free_tech_issue")

    response = instructor_client.get(f"/sessions/{session['id']}/access")

    assert response.status_code == 200, response.text
    grants = response.json()
    assert len(grants) == 1
    assert grants[0]["user_id"] == student.id
    assert grants[0]["name"] == student.name
    assert grants[0]["reason"] == "free_tech_issue"
    assert grants[0]["revoked"] is False


def test_student_cannot_read_the_access_list(
    instructor_client, student_client, student
):
    """L3.4: a student gets 403 from GET /sessions/{id}/access."""
    _, session = _session_with_recording(instructor_client)

    response = student_client.get(f"/sessions/{session['id']}/access")

    assert response.status_code == 403, response.text


def test_assigned_assistant_can_grant_access(
    instructor_client, assistant_client, assistant, student
):
    """L3.4 / LIVE-4: an assistant assigned to the course can grant access."""
    course, session = _session_with_recording(instructor_client)
    assert post_staff(instructor_client, course["id"], assistant.id).status_code == 201

    response = post_grant(assistant_client, session["id"], student.id)

    assert response.status_code == 201, response.text


# --- L3.5: the access rule ---


def test_no_grant_means_no_access(instructor_client, student_client, student):
    """L3.5: a student with no grant has no access."""
    course, session = _session_with_recording(instructor_client)

    assert access_flags(student_client, course["id"]) == {session["id"]: False}


def test_valid_grant_means_access(instructor_client, student_client, student):
    """L3.5: a student with a valid grant has access."""
    course, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)

    assert access_flags(student_client, course["id"]) == {session["id"]: True}


def test_expired_grant_means_no_access(
    instructor_client, student_client, student, db_session
):
    """L3.5: a grant whose expires_at is in the past gives no access."""
    course, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)
    expire_grant(db_session, student.id, session["id"])

    assert access_flags(student_client, course["id"]) == {session["id"]: False}


def test_revoked_grant_means_no_access(instructor_client, student_client, student):
    """L3.5: a revoked grant gives no access."""
    course, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)
    assert post_revoke(instructor_client, session["id"], student.id).status_code == 204

    assert access_flags(student_client, course["id"]) == {session["id"]: False}


def test_session_access_days_override_gives_two_day_expiry(
    instructor_client, student, db_session
):
    """L3.5: a session with access_days=2 gives grants that last about 2 days."""
    _, session = _session_with_recording(instructor_client, access_days=2)

    new_grant(instructor_client, session["id"], student.id)

    assert_about_days(grant_length(db_session, student.id, session["id"]), 2)


def test_default_expiry_is_seven_days_without_a_setting(
    instructor_client, student, db_session
):
    """L3.5 / L3.7: with no platform setting row, grants last about 7 days."""
    _, session = _session_with_recording(instructor_client)

    new_grant(instructor_client, session["id"], student.id)

    assert_about_days(grant_length(db_session, student.id, session["id"]), 7)


def test_platform_setting_of_ten_days_changes_the_default(
    instructor_client, student, db_session
):
    """L3.5 / L3.7: a platform_settings row recording_access_days = "10" makes new grants last 10 days."""
    set_platform_setting(db_session, "recording_access_days", "10")
    _, session = _session_with_recording(instructor_client)

    new_grant(instructor_client, session["id"], student.id)

    assert_about_days(grant_length(db_session, student.id, session["id"]), 10)


def test_session_override_beats_the_platform_setting(
    instructor_client, student, db_session
):
    """L3.5: the per-session access_days wins over the platform default."""
    set_platform_setting(db_session, "recording_access_days", "10")
    _, session = _session_with_recording(instructor_client, access_days=2)

    new_grant(instructor_client, session["id"], student.id)

    assert_about_days(grant_length(db_session, student.id, session["id"]), 2)


# --- L3.7: platform settings table ---


def test_platform_setting_key_is_unique(db_session):
    """L3.7: platform_settings keeps one row per key."""
    set_platform_setting(db_session, "recording_access_days", "7")

    with pytest.raises(IntegrityError):
        set_platform_setting(db_session, "recording_access_days", "8")


def test_changing_the_setting_affects_only_new_grants(
    instructor_client, student, make_user, db_session
):
    """L3.7: changing the default changes later grants; existing grants keep their expiry."""
    from app.models import PlatformSetting

    other_student = make_user(role="student", name="Second Student")
    set_platform_setting(db_session, "recording_access_days", "7")
    _, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)

    db_session.expire_all()
    db_session.get(PlatformSetting, "recording_access_days").value = "3"
    db_session.commit()
    new_grant(instructor_client, session["id"], other_student.id)

    assert_about_days(grant_length(db_session, student.id, session["id"]), 7)
    assert_about_days(grant_length(db_session, other_student.id, session["id"]), 3)


# --- L3.6: recording endpoint ---


def test_recording_link_is_returned_with_access(
    instructor_client, student_client, student
):
    """L3.6: a student with a valid grant gets the recording URL."""
    _, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)

    response = get_recording(student_client, session["id"])

    assert response.status_code == 200, response.text
    assert response.json() == {"url": ZOOM_RECORDING_URL}


def test_recording_link_is_refused_without_access(instructor_client, student_client):
    """L3.6: a student with no grant gets 403 and no link."""
    _, session = _session_with_recording(instructor_client)

    response = get_recording(student_client, session["id"])

    assert response.status_code == 403, response.text
    assert ZOOM_RECORDING_URL not in response.text


def test_recording_link_is_refused_after_expiry(
    instructor_client, student_client, student, db_session
):
    """L3.6: an expired grant gets 403, so the link is not returned."""
    _, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)
    expire_grant(db_session, student.id, session["id"])

    response = get_recording(student_client, session["id"])

    assert response.status_code == 403, response.text
    assert ZOOM_RECORDING_URL not in response.text


def test_recording_endpoint_says_no_recording_when_none_is_set(
    instructor_client, student_client, student
):
    """L3.6: with access but no recording link, the endpoint returns 404 "No recording yet"."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    new_grant(instructor_client, session["id"], student.id)

    response = get_recording(student_client, session["id"])

    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "No recording yet"


# --- K1: a student sees the recording only while access is valid ---


def test_student_loses_the_recording_link_at_once_after_revoke(
    instructor_client, student_client, student
):
    """K1 AC2: the recording link is shown only while access is valid; revoke ends it at once."""
    _, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)
    assert get_recording(student_client, session["id"]).status_code == 200

    assert post_revoke(instructor_client, session["id"], student.id).status_code == 204

    assert get_recording(student_client, session["id"]).status_code == 403


# --- LIVE-4: grants are per student and per session ---


def test_grant_for_one_student_does_not_open_the_session_for_another(
    instructor_client, student, make_user, make_client
):
    """LIVE-4: another student gets 403 for a session granted to someone else."""
    _, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id)
    other_student = make_user(role="student", name="Other Student")
    other_client = logged_in_client(make_client, other_student)

    response = get_recording(other_client, session["id"])

    assert response.status_code == 403, response.text


def test_grant_for_one_session_does_not_open_another_session(
    instructor_client, student_client, student
):
    """LIVE-4: a grant for one session does not open a second session in the same course."""
    course, first = _session_with_recording(instructor_client)
    second = new_session(
        instructor_client, course["id"], recording_url=ZOOM_RECORDING_URL
    )
    new_grant(instructor_client, first["id"], student.id)

    response = get_recording(student_client, second["id"])

    assert response.status_code == 403, response.text


# --- LIVE-5: admin sets the default and the per-session override ---


def test_admin_sets_a_session_override_that_shortens_access(
    instructor_client, admin_client, student, db_session
):
    """LIVE-5: an admin sets access_days on a session and new grants use it."""
    _course, session = _session_with_recording(instructor_client)
    assert patch_session(admin_client, session["id"], access_days=3).status_code == 200
    new_grant(instructor_client, session["id"], student.id)

    assert_about_days(grant_length(db_session, student.id, session["id"]), 3)


def test_admin_can_grant_access(
    admin_client, instructor_client, admin, student, db_session
):
    """LIVE-5 / LIVE-4: an admin can grant access and the grant records the admin."""
    _, session = _session_with_recording(instructor_client)

    response = post_grant(admin_client, session["id"], student.id)

    assert response.status_code == 201, response.text
    assert grant_row(db_session, student.id, session["id"]).granted_by_id == admin.id


# --- LIVE-6: free access for a technical problem ---


def test_free_tech_issue_grant_gives_access(instructor_client, student_client, student):
    """LIVE-6: a free_tech_issue grant opens the recording like a paid one."""
    _, session = _session_with_recording(instructor_client)
    new_grant(instructor_client, session["id"], student.id, reason="free_tech_issue")

    response = get_recording(student_client, session["id"])

    assert response.status_code == 200, response.text
    assert response.json() == {"url": ZOOM_RECORDING_URL}
