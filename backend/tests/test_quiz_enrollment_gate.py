"""Tests for the enrollment gate on quizzes (P5.7): only enrolled learners may open or start a quiz.

Contract these tests assume:
- GET /lessons/{id}/quiz and POST /lessons/{id}/attempts: a student with no active enrollment in the
  quiz's course gets 403 "Enroll in this course to take this quiz". No attempt row is created.
- An enrolled student gets the normal result (GET 200, POST attempts 201).
- A dropped enrollment gets the same 403 as no enrollment.
- Managers (course owner, assigned assistant, admin) are not gated. Their GET quiz is 200.
  Starting an attempt is still refused for managers, with a 403 whose detail is not the enroll message.
"""

from sqlalchemy import text

from tests.conftest_phase2 import *
from tests.phase4_helpers import get_quiz, new_attempt, post_attempt
from tests.phase5_helpers import (
    L,
    build_course,
    delete_enroll,
    enrolled_learner,
    learner,
    new_enroll,
)

QUIZ_LOCKED = "Enroll in this course to take this quiz"


def _quiz_lesson(instructor_client):
    """A published course with one quiz lesson. Returns (course id, lesson id)."""
    built = build_course(instructor_client, [[L("quiz")]])
    return built["course"]["id"], built["lessons"][0]


def _attempt_count(db_session):
    """How many quiz attempt rows exist, read fresh from the database."""
    db_session.commit()
    return db_session.execute(text("SELECT count(*) FROM quiz_attempts")).scalar()


def test_unenrolled_student_cannot_open_the_quiz(
    instructor_client, make_client, make_user
):
    """P5.7: GET /lessons/{id}/quiz for a student with no enrollment is 403 with the gate message."""
    _, lesson_id = _quiz_lesson(instructor_client)
    client, _ = learner(make_client, make_user)

    response = get_quiz(client, lesson_id)

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == QUIZ_LOCKED


def test_unenrolled_student_cannot_start_an_attempt_and_no_row_is_made(
    instructor_client, make_client, make_user, db_session
):
    """P5.7: POST /lessons/{id}/attempts for an unenrolled student is 403 and creates no attempt row."""
    _, lesson_id = _quiz_lesson(instructor_client)
    client, _ = learner(make_client, make_user)

    response = post_attempt(client, lesson_id)

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == QUIZ_LOCKED
    assert _attempt_count(db_session) == 0


def test_enrolled_student_can_open_the_quiz(instructor_client, make_client, make_user):
    """P5.7: an enrolled student gets 200 on GET /lessons/{id}/quiz."""
    course_id, lesson_id = _quiz_lesson(instructor_client)
    client, _ = enrolled_learner(make_client, make_user, course_id)

    response = get_quiz(client, lesson_id)

    assert response.status_code == 200, response.text


def test_enrolled_student_can_start_an_attempt(
    instructor_client, make_client, make_user
):
    """P5.7: an enrolled student gets 201 when starting an attempt."""
    course_id, lesson_id = _quiz_lesson(instructor_client)
    client, _ = enrolled_learner(make_client, make_user, course_id)

    attempt = new_attempt(client, lesson_id)

    assert attempt["id"] is not None


def test_dropped_student_is_gated_on_the_quiz_view_and_on_attempts(
    instructor_client, make_client, make_user, db_session
):
    """P5.7: after a drop, both the quiz view and attempt start return 403 with the gate message."""
    course_id, lesson_id = _quiz_lesson(instructor_client)
    client, _ = enrolled_learner(make_client, make_user, course_id)
    assert delete_enroll(client, course_id).status_code == 204

    quiz_response = get_quiz(client, lesson_id)
    attempt_response = post_attempt(client, lesson_id)

    assert quiz_response.status_code == 403, quiz_response.text
    assert quiz_response.json()["detail"] == QUIZ_LOCKED
    assert attempt_response.status_code == 403, attempt_response.text
    assert attempt_response.json()["detail"] == QUIZ_LOCKED
    assert _attempt_count(db_session) == 0


def test_re_enrolling_restores_quiz_access(instructor_client, make_client, make_user):
    """P5.7: a learner who enrolls again after a drop can start the quiz again."""
    course_id, lesson_id = _quiz_lesson(instructor_client)
    client, _ = enrolled_learner(make_client, make_user, course_id)
    assert delete_enroll(client, course_id).status_code == 204
    assert new_enroll(client, course_id)["status"] == "active"

    response = post_attempt(client, lesson_id)

    assert response.status_code == 201, response.text


def test_course_owner_is_not_gated_on_the_quiz_view(instructor_client):
    """P5.7: the course owner reads the quiz without enrolling (200)."""
    _, lesson_id = _quiz_lesson(instructor_client)

    response = get_quiz(instructor_client, lesson_id)

    assert response.status_code == 200, response.text


def test_admin_is_not_gated_on_the_quiz_view(admin_client, instructor_client):
    """P5.7: an admin reads the quiz without enrolling (200)."""
    _, lesson_id = _quiz_lesson(instructor_client)

    response = get_quiz(admin_client, lesson_id)

    assert response.status_code == 200, response.text


def test_manager_starting_an_attempt_is_refused_for_a_reason_other_than_enrollment(
    instructor_client,
):
    """P5.7: managers are not gated by enrollment. Their attempt start is refused with 403, but not for the enroll reason."""
    _, lesson_id = _quiz_lesson(instructor_client)

    response = post_attempt(instructor_client, lesson_id)

    assert response.status_code == 403, response.text
    assert response.json()["detail"] != QUIZ_LOCKED


def test_gate_applies_to_each_course_separately(
    instructor_client, make_client, make_user
):
    """P5.7: enrolling in one course does not open the quiz of another course."""
    first_course, _ = _quiz_lesson(instructor_client)
    _, second_lesson = _quiz_lesson(instructor_client)
    client, _ = enrolled_learner(make_client, make_user, first_course)

    response = get_quiz(client, second_lesson)

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == QUIZ_LOCKED
