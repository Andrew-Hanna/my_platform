"""Tests for enrolling in and leaving a course (P5 enrollment: enroll, unenroll, reactivate, unique rows).

Contract these tests assume (the app code does not exist yet; tests/phase5_helpers.py lists the endpoints):
- POST /courses/{id}/enroll: student only. Published course only (draft or unknown is 404).
  201 {"course_id", "status": "active"}. Enrolled already: 409 "Already enrolled".
  Staff (owner instructor, assistant, admin): 403 "Only learners can enroll".
- DELETE /courses/{id}/enroll: 204, status becomes "dropped". Not enrolled: 404.
- Re-enrolling after a drop reactivates the same enrollments row and keeps lesson progress.
- Enrollment rows are unique per (user_id, course_id).
- Logged out: 401. Changing requests need the CSRF header (403 without it).
"""

import pytest

from tests.conftest_phase2 import *
from tests.phase2_helpers import logged_in_client
from tests.phase5_helpers import (
    L,
    build_course,
    delete_enroll,
    draft_course,
    enrollment_for,
    enrollment_rows,
    get_player,
    learner,
    new_complete,
    new_enroll,
    post_enroll,
)

ALREADY_ENROLLED = "Already enrolled"
LEARNERS_ONLY = "Only learners can enroll"


# --- enrolling ---


def test_student_enrolls_in_a_published_course(
    instructor_client, make_client, make_user, db_session
):
    """P5.1: a student enrolling in a published course gets 201 and an active enrollment row."""
    course = build_course(instructor_client, [[L("text")]])["course"]
    client, user = learner(make_client, make_user)

    response = post_enroll(client, course["id"])

    assert response.status_code == 201, response.text
    assert response.json() == {"course_id": course["id"], "status": "active"}
    row = enrollment_for(db_session, user.id, course["id"])
    assert row["status"] == "active"
    assert row["enrolled_at"] is not None


def test_enrolling_twice_is_409_and_keeps_one_row(
    instructor_client, make_client, make_user, db_session
):
    """P5.1: a second enroll while active returns 409 "Already enrolled" and creates no new row."""
    course = build_course(instructor_client, [[L("text")]])["course"]
    client, user = learner(make_client, make_user)
    new_enroll(client, course["id"])

    response = post_enroll(client, course["id"])

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == ALREADY_ENROLLED
    assert len(enrollment_rows(db_session, user.id, course["id"])) == 1


@pytest.mark.parametrize("staff_role", ["instructor", "assistant", "admin"])
def test_staff_cannot_enroll(
    instructor_client, make_client, make_user, db_session, staff_role
):
    """P5.1: instructors, assistants and admins get 403 "Only learners can enroll" and no row is created."""
    course = build_course(instructor_client, [[L("text")]])["course"]
    staff = make_user(role=staff_role)
    client = logged_in_client(make_client, staff)

    response = post_enroll(client, course["id"])

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == LEARNERS_ONLY
    assert enrollment_rows(db_session, staff.id, course["id"]) == []


def test_course_owner_cannot_enroll_in_their_own_course(
    instructor_client, instructor, db_session
):
    """P5.1: the instructor who owns a published course is staff, so enrolling gets 403."""
    course = build_course(instructor_client, [[L("text")]])["course"]

    response = post_enroll(instructor_client, course["id"])

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == LEARNERS_ONLY
    assert enrollment_rows(db_session, instructor.id, course["id"]) == []


def test_enrolling_in_a_draft_course_is_404(
    instructor_client, make_client, make_user, db_session
):
    """P5.1: a draft course is not open for enrollment. The student gets 404 and no row is created."""
    course, _ = draft_course(instructor_client, [L("text")])
    client, user = learner(make_client, make_user)

    response = post_enroll(client, course["id"])

    assert response.status_code == 404, response.text
    assert enrollment_rows(db_session, user.id, course["id"]) == []


def test_enrolling_in_an_unknown_course_is_404(make_client, make_user):
    """P5.1: a course id that does not exist gives 404."""
    client, _ = learner(make_client, make_user)

    response = post_enroll(client, 999_999)

    assert response.status_code == 404, response.text


def test_anonymous_enroll_is_401(instructor_client, client):
    """P5.1: a logged-out visitor gets 401 on enroll (the CSRF header is valid)."""
    course = build_course(instructor_client, [[L("text")]])["course"]

    response = post_enroll(client, course["id"])

    assert response.status_code == 401, response.text


def test_enroll_without_csrf_header_is_refused(
    instructor_client, make_client, make_user, db_session
):
    """P5.1: a POST to enroll without the X-CSRF-Token header is refused with 403 and creates no row."""
    course = build_course(instructor_client, [[L("text")]])["course"]
    client, user = learner(make_client, make_user)

    response = client.post(f"/courses/{course['id']}/enroll")

    assert response.status_code == 403, response.text
    assert enrollment_rows(db_session, user.id, course["id"]) == []


# --- leaving ---


def test_student_unenrolls_and_the_row_becomes_dropped(
    instructor_client, make_client, make_user, db_session
):
    """P5.2: DELETE /courses/{id}/enroll returns 204 and sets the enrollment status to dropped."""
    course = build_course(instructor_client, [[L("text")]])["course"]
    client, user = learner(make_client, make_user)
    new_enroll(client, course["id"])

    response = delete_enroll(client, course["id"])

    assert response.status_code == 204, response.text
    assert enrollment_for(db_session, user.id, course["id"])["status"] == "dropped"


def test_unenrolling_when_not_enrolled_is_404(
    instructor_client, make_client, make_user
):
    """P5.2: dropping a course you never joined gives 404."""
    course = build_course(instructor_client, [[L("text")]])["course"]
    client, _ = learner(make_client, make_user)

    response = delete_enroll(client, course["id"])

    assert response.status_code == 404, response.text


def test_unenrolling_twice_is_404(instructor_client, make_client, make_user):
    """P5.2: once dropped, a second drop finds no active enrollment and gives 404."""
    course = build_course(instructor_client, [[L("text")]])["course"]
    client, _ = learner(make_client, make_user)
    new_enroll(client, course["id"])
    assert delete_enroll(client, course["id"]).status_code == 204

    response = delete_enroll(client, course["id"])

    assert response.status_code == 404, response.text


def test_anonymous_unenroll_is_401(instructor_client, client):
    """P5.2: a logged-out visitor gets 401 on unenroll."""
    course = build_course(instructor_client, [[L("text")]])["course"]

    response = delete_enroll(client, course["id"])

    assert response.status_code == 401, response.text


# --- re-enrolling ---


def test_reenrolling_after_dropping_reactivates_the_same_row(
    instructor_client, make_client, make_user, db_session
):
    """P5.2: enrolling again after a drop returns 201 active, on the same row (still one row per learner and course)."""
    course = build_course(instructor_client, [[L("text")]])["course"]
    client, user = learner(make_client, make_user)
    new_enroll(client, course["id"])
    original = enrollment_for(db_session, user.id, course["id"])
    assert delete_enroll(client, course["id"]).status_code == 204

    response = post_enroll(client, course["id"])

    assert response.status_code == 201, response.text
    assert response.json() == {"course_id": course["id"], "status": "active"}
    rows = enrollment_rows(db_session, user.id, course["id"])
    assert len(rows) == 1
    assert rows[0]["id"] == original["id"]
    assert rows[0]["status"] == "active"


def test_reenrolling_keeps_lesson_progress(
    instructor_client, make_client, make_user, db_session
):
    """P5.2: lesson progress survives a drop, so the player still shows the lesson as completed after re-enrolling."""
    built = build_course(instructor_client, [[L("text"), L("text")]])
    first_lesson = built["lessons"][0]
    client, _ = learner(make_client, make_user)
    new_enroll(client, built["course"]["id"])
    new_complete(client, first_lesson)
    assert delete_enroll(client, built["course"]["id"]).status_code == 204
    assert new_enroll(client, built["course"]["id"])["status"] == "active"

    response = get_player(client, built["course"]["id"])

    assert response.status_code == 200, response.text
    lessons = response.json()["sections"][0]["lessons"]
    assert lessons[0]["id"] == first_lesson
    assert lessons[0]["completed"] is True
    assert lessons[1]["completed"] is False


def test_each_learner_has_their_own_enrollment(
    instructor_client, make_client, make_user, db_session
):
    """P5.1: two students enrolling in one course get two rows, and dropping one leaves the other active."""
    course = build_course(instructor_client, [[L("text")]])["course"]
    first_client, first = learner(make_client, make_user, name="First Learner")
    second_client, second = learner(make_client, make_user, name="Second Learner")
    new_enroll(first_client, course["id"])
    new_enroll(second_client, course["id"])

    assert delete_enroll(first_client, course["id"]).status_code == 204

    assert enrollment_for(db_session, first.id, course["id"])["status"] == "dropped"
    assert enrollment_for(db_session, second.id, course["id"])["status"] == "active"


def test_enrolling_in_one_course_does_not_enroll_in_another(
    instructor_client, make_client, make_user
):
    """P5.1: enrollment is per course. A second course stays closed to a learner who joined the first."""
    first = build_course(instructor_client, [[L("text")]], title="Course One")
    second = build_course(instructor_client, [[L("text")]], title="Course Two")
    client, _ = learner(make_client, make_user)
    new_enroll(client, first["course"]["id"])

    response = get_player(client, second["course"]["id"])

    assert response.status_code == 403, response.text
