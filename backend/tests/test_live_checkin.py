"""Tests for check-in codes, QR check-in, the attendance report and manual attendance (L3.8, L3.9, L3.10, K2)."""

import re
from datetime import datetime

import pytest

from tests.conftest_phase2 import *
from tests.helpers import utc_now
from tests.phase2_helpers import post_staff
from tests.phase3_helpers import (
    attendance_rows,
    expire_grant,
    get_attendance,
    get_checkin_code_response,
    new_checkin_code,
    new_grant,
    new_live_course,
    new_session,
    post_checkin,
    post_manual_attendance,
    set_window,
)

INVALID_CODE_DETAIL = (
    "That code is not valid. Ask your teacher to show the current code."
)


@pytest.fixture(autouse=True)
def fixed_window(monkeypatch):
    """Pin the check-in window to 100 so codes are the same across one test's calls."""
    set_window(monkeypatch, 100)


def _session_for_student(instructor_client, student):
    """A session in a new course, with the student granted access. Returns the session JSON."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    new_grant(instructor_client, session["id"], student.id)
    return session


# --- L3.8: rotating check-in code ---


def test_checkin_code_is_six_digits_with_seconds_left(instructor_client):
    """L3.8: the code is 6 digits and seconds_left is between 1 and 30."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])

    response = get_checkin_code_response(instructor_client, session["id"])

    assert response.status_code == 200, response.text
    body = response.json()
    assert re.fullmatch(r"\d{6}", body["code"])
    assert 1 <= body["seconds_left"] <= 30


def test_checkin_code_changes_when_the_window_changes(instructor_client, monkeypatch):
    """L3.8: codes for window 100 and window 101 are different."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    code_in_100 = new_checkin_code(instructor_client, session["id"])

    set_window(monkeypatch, 101)
    code_in_101 = new_checkin_code(instructor_client, session["id"])

    assert code_in_100 != code_in_101


def test_old_code_is_refused_in_the_next_window(
    instructor_client, student_client, student, monkeypatch
):
    """L3.8: the code from window 100 stops working in window 101."""
    session = _session_for_student(instructor_client, student)
    old_code = new_checkin_code(instructor_client, session["id"])

    set_window(monkeypatch, 101)
    response = post_checkin(student_client, session["id"], old_code)

    assert response.status_code == 400, response.text
    assert response.json()["detail"] == INVALID_CODE_DETAIL


def test_current_code_is_accepted_in_its_own_window(
    instructor_client, student_client, student
):
    """L3.8: the code shown in the current window checks a student in."""
    session = _session_for_student(instructor_client, student)
    code = new_checkin_code(instructor_client, session["id"])

    response = post_checkin(student_client, session["id"], code)

    assert response.status_code == 201, response.text


def test_code_from_one_session_is_refused_in_another(
    instructor_client, student_client, student
):
    """K2 AC1: a code shown for one session cannot be used in another session."""
    course = new_live_course(instructor_client)
    first = new_session(instructor_client, course["id"], title="Week 1")
    second = new_session(instructor_client, course["id"], title="Week 2")
    new_grant(instructor_client, second["id"], student.id)
    code_for_first = new_checkin_code(instructor_client, first["id"])

    response = post_checkin(student_client, second["id"], code_for_first)

    assert response.status_code == 400, response.text


def test_student_cannot_read_the_checkin_code(
    instructor_client, student_client, student
):
    """L3.8: a student gets 403 from GET /sessions/{id}/checkin-code."""
    session = _session_for_student(instructor_client, student)

    response = get_checkin_code_response(student_client, session["id"])

    assert response.status_code == 403, response.text


def test_anonymous_cannot_read_the_checkin_code(instructor_client, client):
    """L3.8: an anonymous caller gets 401 from GET /sessions/{id}/checkin-code."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])

    response = get_checkin_code_response(client, session["id"])

    assert response.status_code == 401, response.text


# --- L3.9: student check-in ---


def test_correct_code_checks_a_student_in(instructor_client, student_client, student):
    """L3.9: a student with access who sends the current code gets 201 checked_in true."""
    session = _session_for_student(instructor_client, student)
    code = new_checkin_code(instructor_client, session["id"])

    response = post_checkin(student_client, session["id"], code)

    assert response.status_code == 201, response.text
    assert response.json() == {"checked_in": True}


def test_second_checkin_is_reported_as_already_checked_in(
    instructor_client, student_client, student
):
    """L3.9: a duplicate check-in returns 200 with checked_in false and the detail message."""
    session = _session_for_student(instructor_client, student)
    code = new_checkin_code(instructor_client, session["id"])
    assert post_checkin(student_client, session["id"], code).status_code == 201

    response = post_checkin(student_client, session["id"], code)

    assert response.status_code == 200, response.text
    assert response.json()["checked_in"] is False
    assert response.json()["detail"] == "Already checked in"


def test_duplicate_checkin_does_not_create_a_second_row(
    instructor_client, student_client, student, db_session
):
    """L3.9: the attendance table keeps one row per student per session."""
    session = _session_for_student(instructor_client, student)
    code = new_checkin_code(instructor_client, session["id"])
    post_checkin(student_client, session["id"], code)
    post_checkin(student_client, session["id"], code)

    assert len(attendance_rows(db_session, session["id"])) == 1


def test_wrong_code_is_refused_with_400(instructor_client, student_client, student):
    """L3.9: a code that does not match returns 400 with the teacher message."""
    session = _session_for_student(instructor_client, student)

    response = post_checkin(student_client, session["id"], "000000")

    assert response.status_code == 400, response.text
    assert response.json()["detail"] == INVALID_CODE_DETAIL


def test_student_without_access_is_refused_even_with_the_right_code(
    instructor_client, student_client, student
):
    """L3.9: a student with no grant gets 403, even with the current code."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    code = new_checkin_code(instructor_client, session["id"])

    response = post_checkin(student_client, session["id"], code)

    assert response.status_code == 403, response.text


def test_student_with_expired_access_is_refused(
    instructor_client, student_client, student, db_session
):
    """L3.9: a student whose grant has expired gets 403 at check-in."""
    session = _session_for_student(instructor_client, student)
    expire_grant(db_session, student.id, session["id"])
    code = new_checkin_code(instructor_client, session["id"])

    response = post_checkin(student_client, session["id"], code)

    assert response.status_code == 403, response.text


def test_anonymous_checkin_is_refused_with_401(instructor_client, client, student):
    """L3.9: an anonymous caller gets 401 from check-in."""
    session = _session_for_student(instructor_client, student)
    code = new_checkin_code(instructor_client, session["id"])

    response = post_checkin(client, session["id"], code)

    assert response.status_code == 401, response.text


def test_staff_code_scan_is_not_recorded_as_attendance(instructor_client, db_session):
    """L3.9: a non-student (the course owner) using the code is never recorded as attendance."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    code = new_checkin_code(instructor_client, session["id"])

    response = post_checkin(instructor_client, session["id"], code)

    assert response.status_code >= 400, response.text
    assert attendance_rows(db_session, session["id"]) == []


# --- L3.10 and K2 AC2: the attendance report ---


def test_report_lists_qr_checkins_with_method_qr(
    instructor_client, student_client, student
):
    """L3.10 / K2 AC2: a QR check-in appears in the report with method "qr" and the student's name."""
    session = _session_for_student(instructor_client, student)
    code = new_checkin_code(instructor_client, session["id"])
    post_checkin(student_client, session["id"], code)

    response = get_attendance(instructor_client, session["id"])

    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == 1
    assert rows[0]["user_id"] == student.id
    assert rows[0]["name"] == student.name
    assert rows[0]["method"] == "qr"


def test_report_shows_when_the_student_checked_in(
    instructor_client, student_client, student
):
    """K2 AC2: the report gives the check-in time, close to now."""
    session = _session_for_student(instructor_client, student)
    code = new_checkin_code(instructor_client, session["id"])
    post_checkin(student_client, session["id"], code)

    response = get_attendance(instructor_client, session["id"])

    checked_in_at = datetime.fromisoformat(response.json()[0]["checked_in_at"])
    assert 0 <= (utc_now() - checked_in_at).total_seconds() < 300


def test_manual_attendance_is_recorded_with_method_manual(
    instructor_client, student, db_session
):
    """L3.10: a manager can mark a student present; the report shows method "manual"."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    new_grant(instructor_client, session["id"], student.id)

    response = post_manual_attendance(instructor_client, session["id"], student.id)

    assert response.status_code == 201, response.text
    rows = get_attendance(instructor_client, session["id"]).json()
    assert rows[0]["method"] == "manual"


def test_second_manual_attendance_is_reported_as_already_checked_in(
    instructor_client, student
):
    """L3.10: marking the same student again returns 200 with checked_in false."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    post_manual_attendance(instructor_client, session["id"], student.id)

    response = post_manual_attendance(instructor_client, session["id"], student.id)

    assert response.status_code == 200, response.text
    assert response.json()["checked_in"] is False


def test_manual_attendance_for_a_non_student_is_rejected(instructor_client, assistant):
    """L3.10: only students can be marked present (422 for an assistant)."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])

    response = post_manual_attendance(instructor_client, session["id"], assistant.id)

    assert response.status_code == 422, response.text


def test_student_cannot_read_the_attendance_report(
    instructor_client, student_client, student
):
    """L3.10: a student gets 403 from the attendance report."""
    session = _session_for_student(instructor_client, student)

    response = get_attendance(student_client, session["id"])

    assert response.status_code == 403, response.text


def test_assigned_assistant_can_read_the_attendance_report(
    instructor_client, assistant_client, assistant
):
    """L3.10: an assistant assigned to the course can read the report."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    assert post_staff(instructor_client, course["id"], assistant.id).status_code == 201

    response = get_attendance(assistant_client, session["id"])

    assert response.status_code == 200, response.text
