"""Tests for the course player and lesson endpoints (P5 player, lesson view, mark viewed, mark complete).

Contract these tests assume (tests/phase5_helpers.py lists the endpoints):
- GET /courses/{id}/player: enrolled (active) student, or a manager (course instructor, assigned assistant, admin).
  200 {"course": {"id","title","slug"}, "progress_percent", "is_complete", "next_lesson_id",
  "sections": [{"id","title","lessons": [{"id","title","content_type","is_required","position","completed"}]}]}.
  Lesson bodies never appear here. Not enrolled: 403 "Enroll in this course to see its lessons".
  Unpublished course for a non-manager: 404. Dropped enrollment counts as not enrolled.
- GET /lessons/{id}/view: enrolled student or manager. 200 {"id","title","content_type","body","is_required",
  "completed","previous_lesson_id","next_lesson_id"}. body is the text, the URL, or the file reference.
  Quiz lessons have body null plus "quiz_id". Not enrolled: 403 with the same message.
- POST /lessons/{id}/view: 204, sets last_viewed_at for the learner's enrollment. Not enrolled: 403.
- POST /lessons/{id}/complete: enrolled learner. 200 {"lesson_id","completed": true,"progress_percent","is_complete"}.
  Repeating it keeps the first completed_at. A quiz lesson needs a passed attempt: 409
  "Pass the quiz to complete this lesson". Not enrolled: 403. Staff: 403 "Only learners can complete lessons".
- Every POST needs the CSRF header (403 without it). Logged out: 401.
"""

import pytest

from tests.conftest_phase2 import *
from tests.helpers import post_with_csrf
from tests.phase2_helpers import post_staff
from tests.phase5_helpers import (
    EXPECTED_LOCKED,
    FILE_KEY,
    VIDEO_URL,
    L,
    build_course,
    delete_enroll,
    draft_course,
    enrolled_learner,
    enrollment_for,
    fail_quiz,
    get_lesson_view,
    get_player,
    learner,
    new_complete,
    pass_quiz,
    post_complete,
    post_view,
    progress_row,
)

PLAYER_COURSE_KEYS = {"id", "title", "slug"}
PLAYER_LESSON_KEYS = {
    "id",
    "title",
    "content_type",
    "is_required",
    "position",
    "completed",
}
VIEW_KEYS = {
    "id",
    "title",
    "content_type",
    "body",
    "is_required",
    "completed",
    "previous_lesson_id",
    "next_lesson_id",
}
STAFF_COMPLETE = "Only learners can complete lessons"
QUIZ_NOT_PASSED = "Pass the quiz to complete this lesson"


def _flat_lessons(body):
    """Every lesson in the player response, in order."""
    return [lesson for section in body["sections"] for lesson in section["lessons"]]


# --- GET /courses/{id}/player ---


def test_player_returns_the_course_sections_and_lessons(
    instructor_client, make_client, make_user
):
    """P5.4: an enrolled student gets the course, the progress fields and each section with its lessons."""
    built = build_course(
        instructor_client,
        [[L("text", "Variables"), L("text", "Loops")], [L("video_link", "Demo")]],
        title="Python Basics",
    )
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = get_player(client, built["course"]["id"])

    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {
        "course",
        "progress_percent",
        "is_complete",
        "next_lesson_id",
        "sections",
    }
    assert set(body["course"]) == PLAYER_COURSE_KEYS
    assert body["course"]["title"] == "Python Basics"
    assert body["course"]["slug"] == built["course"]["slug"]
    assert [section["title"] for section in body["sections"]] == ["Week 1", "Week 2"]
    assert [lesson["title"] for lesson in _flat_lessons(body)] == [
        "Variables",
        "Loops",
        "Demo",
    ]
    for lesson in _flat_lessons(body):
        assert set(lesson) == PLAYER_LESSON_KEYS


def test_player_never_includes_lesson_bodies(instructor_client, make_client, make_user):
    """P5.4: the sections list has no lesson bodies. The text of a text lesson does not appear in the response."""
    built = build_course(instructor_client, [[L("text", "Secret intro")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = get_player(client, built["course"]["id"])

    assert response.status_code == 200, response.text
    assert all("body" not in lesson for lesson in _flat_lessons(response.json()))
    assert "Lesson body" not in response.text


def test_player_lists_lessons_in_section_then_lesson_order(
    instructor_client, make_client, make_user
):
    """P5.4: the lesson ids in the player match the course order, with positions counting up in each section (any base)."""
    built = build_course(
        instructor_client,
        [[L("text"), L("text"), L("file")], [L("text"), L("video_link")]],
    )
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    body = get_player(client, built["course"]["id"]).json()

    assert [lesson["id"] for lesson in _flat_lessons(body)] == built["lessons"]
    first_section = body["sections"][0]["lessons"]
    positions = [lesson["position"] for lesson in first_section]
    assert positions == sorted(set(positions)), positions
    assert len(positions) == 3
    assert first_section[2]["content_type"] == "file"


def test_player_marks_completed_lessons_and_reports_progress(
    instructor_client, make_client, make_user
):
    """P5.4: completed flags follow the learner's completions, with progress, is_complete and next lesson filled in."""
    built = build_course(instructor_client, [[L("text"), L("text"), L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    new_complete(client, built["lessons"][0])

    body = get_player(client, built["course"]["id"]).json()

    flags = [lesson["completed"] for lesson in _flat_lessons(body)]
    assert flags == [True, False, False]
    assert body["progress_percent"] == 33
    assert body["is_complete"] is False
    assert body["next_lesson_id"] == built["lessons"][1]


def test_player_shows_optional_lessons_with_is_required_false(
    instructor_client, make_client, make_user
):
    """P5.4: is_required is false for an optional lesson in the player."""
    built = build_course(instructor_client, [[L("text", required=False), L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    lessons = _flat_lessons(get_player(client, built["course"]["id"]).json())

    assert [lesson["is_required"] for lesson in lessons] == [False, True]


def test_player_requires_enrollment_for_students(
    instructor_client, make_client, make_user
):
    """P5.4: a student who has not enrolled gets 403 with the enroll message."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = learner(make_client, make_user)

    response = get_player(client, built["course"]["id"])

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == EXPECTED_LOCKED


def test_dropped_enrollment_is_treated_as_not_enrolled(
    instructor_client, make_client, make_user
):
    """P5.4: after a drop, the player is closed again with the same 403 message."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    assert delete_enroll(client, built["course"]["id"]).status_code == 204

    response = get_player(client, built["course"]["id"])

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == EXPECTED_LOCKED


def test_player_is_open_to_the_course_instructor_even_for_a_draft(
    instructor_client, instructor
):
    """P5.4: the owner instructor sees the player of their own draft course."""
    course, _ = draft_course(instructor_client, [L("text")])

    response = get_player(instructor_client, course["id"])

    assert response.status_code == 200, response.text
    assert response.json()["course"]["id"] == course["id"]


def test_player_is_open_to_an_assigned_assistant(
    instructor_client, assistant, assistant_client
):
    """P5.4: an assistant assigned to the course sees its player."""
    built = build_course(instructor_client, [[L("text")]])
    staff = post_staff(instructor_client, built["course"]["id"], assistant.id)
    assert staff.status_code in (200, 201), staff.text

    response = get_player(assistant_client, built["course"]["id"])

    assert response.status_code == 200, response.text


def test_player_is_open_to_an_admin_for_a_draft(admin_client, instructor_client):
    """P5.4: an admin sees the player of a draft course."""
    course, _ = draft_course(instructor_client, [L("text")])

    response = get_player(admin_client, course["id"])

    assert response.status_code == 200, response.text


def test_player_hides_a_draft_from_a_student_as_404(
    instructor_client, make_client, make_user
):
    """P5.4: an unpublished course is 404 for a student who is not a manager (not 403)."""
    course, _ = draft_course(instructor_client, [L("text")])
    client, _ = learner(make_client, make_user)

    response = get_player(client, course["id"])

    assert response.status_code == 404, response.text


def test_player_hides_a_draft_from_another_instructor_as_404(
    instructor_client, other_instructor_client
):
    """P5.4: a draft course is 404 for an instructor who does not own it."""
    course, _ = draft_course(instructor_client, [L("text")])

    response = get_player(other_instructor_client, course["id"])

    assert response.status_code == 404, response.text


def test_player_for_an_unknown_course_is_404(instructor_client):
    """P5.4: a course id that does not exist gives 404."""
    response = get_player(instructor_client, 999_999)

    assert response.status_code == 404, response.text


def test_player_requires_login(client, instructor_client):
    """P5.4: a logged-out visitor gets 401 on the player."""
    built = build_course(instructor_client, [[L("text")]])

    response = get_player(client, built["course"]["id"])

    assert response.status_code == 401, response.text


def test_player_progress_reaches_100_and_next_lesson_is_null_when_done(
    instructor_client, make_client, make_user
):
    """P5.4: with every required lesson done, the player says is_complete with next_lesson_id null."""
    built = build_course(instructor_client, [[L("text"), L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    for lesson_id in built["lessons"]:
        new_complete(client, lesson_id)

    body = get_player(client, built["course"]["id"]).json()

    assert body["progress_percent"] == 100
    assert body["is_complete"] is True
    assert body["next_lesson_id"] is None


# --- GET /lessons/{id}/view ---


def test_lesson_view_returns_the_text_body_and_flags(
    instructor_client, make_client, make_user
):
    """P5.5: a text lesson shows its body, is_required, completed false and no neighbours on a one-lesson course."""
    built = build_course(instructor_client, [[L("text", "Intro")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = get_lesson_view(client, built["lessons"][0])

    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == VIEW_KEYS
    assert body["id"] == built["lessons"][0]
    assert body["title"] == "Intro"
    assert body["content_type"] == "text"
    assert body["body"] == "Lesson body"
    assert body["is_required"] is True
    assert body["completed"] is False
    assert body["previous_lesson_id"] is None
    assert body["next_lesson_id"] is None


def test_lesson_view_gives_the_url_for_a_video_lesson(
    instructor_client, make_client, make_user
):
    """P5.5: a video_link lesson's body is its URL."""
    built = build_course(instructor_client, [[L("video_link")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    body = get_lesson_view(client, built["lessons"][0]).json()

    assert body["content_type"] == "video_link"
    assert body["body"] == VIDEO_URL


def test_lesson_view_gives_the_file_reference_for_a_file_lesson(
    instructor_client, make_client, make_user
):
    """P5.5: a file lesson's body is its file reference."""
    built = build_course(instructor_client, [[L("file")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    body = get_lesson_view(client, built["lessons"][0]).json()

    assert body["content_type"] == "file"
    assert body["body"] == FILE_KEY


def test_lesson_view_for_a_quiz_has_quiz_id_and_no_body(
    instructor_client, make_client, make_user
):
    """P5.5: a quiz lesson has body null and the quiz id so the page can link to the quiz."""
    built = build_course(instructor_client, [[L("quiz", "Check")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    quiz_lesson = built["lessons"][0]

    body = get_lesson_view(client, quiz_lesson).json()

    assert body["content_type"] == "quiz"
    assert body["body"] is None
    assert body["quiz_id"] == built["quizzes"][quiz_lesson]


def test_lesson_view_shows_completed_after_completing(
    instructor_client, make_client, make_user
):
    """P5.5: the completed flag becomes true after the learner completes the lesson."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    new_complete(client, built["lessons"][0])

    body = get_lesson_view(client, built["lessons"][0]).json()

    assert body["completed"] is True


def test_lesson_view_gives_previous_and_next_across_sections(
    instructor_client, make_client, make_user
):
    """P5.5: previous and next follow course order, including across a section boundary."""
    built = build_course(instructor_client, [[L("text"), L("text")], [L("text")]])
    a, b, c = built["lessons"]
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    first = get_lesson_view(client, a).json()
    middle = get_lesson_view(client, b).json()
    last = get_lesson_view(client, c).json()

    assert (first["previous_lesson_id"], first["next_lesson_id"]) == (None, b)
    assert (middle["previous_lesson_id"], middle["next_lesson_id"]) == (a, c)
    assert (last["previous_lesson_id"], last["next_lesson_id"]) == (b, None)


def test_lesson_view_requires_enrollment(instructor_client, make_client, make_user):
    """P5.5: a student who has not enrolled gets 403 with the enroll message."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = learner(make_client, make_user)

    response = get_lesson_view(client, built["lessons"][0])

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == EXPECTED_LOCKED


def test_lesson_view_is_closed_after_a_drop(instructor_client, make_client, make_user):
    """P5.5: a dropped learner gets 403 on the lesson view."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    assert delete_enroll(client, built["course"]["id"]).status_code == 204

    response = get_lesson_view(client, built["lessons"][0])

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == EXPECTED_LOCKED


def test_lesson_view_is_open_to_managers_without_completion(
    instructor_client, assistant, assistant_client, admin_client
):
    """P5.5: the owner, an assigned assistant and an admin can all open a lesson. Their completed flag is false."""
    built = build_course(instructor_client, [[L("text")]])
    staff = post_staff(instructor_client, built["course"]["id"], assistant.id)
    assert staff.status_code in (200, 201), staff.text
    lesson_id = built["lessons"][0]

    for manager in (instructor_client, assistant_client, admin_client):
        response = get_lesson_view(manager, lesson_id)
        assert response.status_code == 200, response.text
        assert response.json()["completed"] is False


def test_lesson_view_for_an_unknown_lesson_is_404(instructor_client):
    """P5.5: a lesson id that does not exist gives 404 for a manager."""
    response = get_lesson_view(instructor_client, 999_999)

    assert response.status_code == 404, response.text


def test_lesson_view_of_a_draft_is_refused_to_a_non_enrolled_student(
    instructor_client, make_client, make_user
):
    """P5.5: a student who is not enrolled cannot read a lesson of an unpublished course (403 or 404)."""
    _course, lesson_ids = draft_course(instructor_client, [L("text")])
    client, _ = learner(make_client, make_user)

    response = get_lesson_view(client, lesson_ids[0])

    assert response.status_code in (403, 404), response.text


def test_lesson_view_requires_login(client, instructor_client):
    """P5.5: a logged-out visitor gets 401 on the lesson view."""
    built = build_course(instructor_client, [[L("text")]])

    response = get_lesson_view(client, built["lessons"][0])

    assert response.status_code == 401, response.text


# --- POST /lessons/{id}/view ---


def test_viewing_a_lesson_sets_last_viewed_at_and_returns_204(
    instructor_client, make_client, make_user, db_session
):
    """P5.5: POST /lessons/{id}/view returns 204 and stores last_viewed_at on the learner's progress row."""
    built = build_course(instructor_client, [[L("text")]])
    client, user = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = post_view(client, built["lessons"][0])

    assert response.status_code == 204, response.text
    enrollment = enrollment_for(db_session, user.id, built["course"]["id"])
    row = progress_row(db_session, enrollment["id"], built["lessons"][0])
    assert row is not None
    assert row["last_viewed_at"] is not None


def test_viewing_does_not_mark_the_lesson_complete(
    instructor_client, make_client, make_user, db_session
):
    """P5.5: viewing a lesson leaves completed_at empty, so the lesson is still not complete."""
    built = build_course(instructor_client, [[L("text")]])
    client, user = enrolled_learner(make_client, make_user, built["course"]["id"])
    assert post_view(client, built["lessons"][0]).status_code == 204

    enrollment = enrollment_for(db_session, user.id, built["course"]["id"])
    row = progress_row(db_session, enrollment["id"], built["lessons"][0])
    body = get_player(client, built["course"]["id"]).json()

    assert row["completed_at"] is None
    assert body["sections"][0]["lessons"][0]["completed"] is False
    assert body["is_complete"] is False


def test_viewing_again_moves_last_viewed_at_forward(
    instructor_client, make_client, make_user, db_session
):
    """P5.5: a second view updates last_viewed_at to a time no earlier than the first."""
    built = build_course(instructor_client, [[L("text")]])
    client, user = enrolled_learner(make_client, make_user, built["course"]["id"])
    enrollment = enrollment_for(db_session, user.id, built["course"]["id"])
    post_view(client, built["lessons"][0])
    first = progress_row(db_session, enrollment["id"], built["lessons"][0])[
        "last_viewed_at"
    ]

    assert post_view(client, built["lessons"][0]).status_code == 204

    second = progress_row(db_session, enrollment["id"], built["lessons"][0])[
        "last_viewed_at"
    ]
    assert second >= first


def test_view_post_requires_enrollment(instructor_client, make_client, make_user):
    """P5.5: a student who has not enrolled gets 403 on POST /lessons/{id}/view."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = learner(make_client, make_user)

    response = post_view(client, built["lessons"][0])

    assert response.status_code == 403, response.text


def test_view_post_without_csrf_is_refused(instructor_client, make_client, make_user):
    """P5.5: POST /lessons/{id}/view without the CSRF header is refused with 403."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = client.post(f"/lessons/{built['lessons'][0]}/view")

    assert response.status_code == 403, response.text


# --- POST /lessons/{id}/complete ---


def test_completing_a_text_lesson_returns_the_progress_summary(
    instructor_client, make_client, make_user, db_session
):
    """P5.6: completing one of two required lessons returns 200 with completed true, 50 percent and is_complete false."""
    built = build_course(instructor_client, [[L("text"), L("text")]])
    client, user = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = post_complete(client, built["lessons"][0])

    assert response.status_code == 200, response.text
    assert set(response.json()) == {
        "lesson_id",
        "completed",
        "progress_percent",
        "is_complete",
    }
    assert response.json() == {
        "lesson_id": built["lessons"][0],
        "completed": True,
        "progress_percent": 50,
        "is_complete": False,
    }
    enrollment = enrollment_for(db_session, user.id, built["course"]["id"])
    row = progress_row(db_session, enrollment["id"], built["lessons"][0])
    assert row["completed_at"] is not None


def test_completing_the_last_required_lesson_sets_is_complete(
    instructor_client, make_client, make_user
):
    """P5.6: completing the only required lesson returns is_complete true and 100 percent."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    body = new_complete(client, built["lessons"][0])

    assert body["progress_percent"] == 100
    assert body["is_complete"] is True


def test_completing_twice_is_idempotent_and_keeps_the_first_completed_at(
    instructor_client, make_client, make_user, db_session
):
    """P5.6: a second complete returns 200 and keeps the completed_at from the first call."""
    built = build_course(instructor_client, [[L("text")]])
    client, user = enrolled_learner(make_client, make_user, built["course"]["id"])
    enrollment = enrollment_for(db_session, user.id, built["course"]["id"])
    new_complete(client, built["lessons"][0])
    first = progress_row(db_session, enrollment["id"], built["lessons"][0])[
        "completed_at"
    ]

    response = post_complete(client, built["lessons"][0])

    assert response.status_code == 200, response.text
    assert response.json()["completed"] is True
    second = progress_row(db_session, enrollment["id"], built["lessons"][0])[
        "completed_at"
    ]
    assert second == first


@pytest.mark.parametrize("kind", ["text", "video_link", "file"])
def test_every_non_quiz_lesson_type_can_be_completed(
    instructor_client, make_client, make_user, kind
):
    """P5.6: text, video_link and file lessons can all be marked complete."""
    built = build_course(instructor_client, [[L(kind)]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = post_complete(client, built["lessons"][0])

    assert response.status_code == 200, response.text
    assert response.json()["completed"] is True


def test_completing_an_optional_lesson_is_allowed_and_changes_no_totals(
    instructor_client, make_client, make_user
):
    """P5.6: an optional lesson can be marked complete. The progress percent stays the same."""
    built = build_course(instructor_client, [[L("text", required=False), L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = post_complete(client, built["lessons"][0])

    assert response.status_code == 200, response.text
    assert response.json() == {
        "lesson_id": built["lessons"][0],
        "completed": True,
        "progress_percent": 0,
        "is_complete": False,
    }


def test_completing_a_quiz_before_passing_is_409(
    instructor_client, make_client, make_user, db_session
):
    """P5.6: a quiz lesson cannot be marked complete until the learner passes it (409, no progress saved)."""
    built = build_course(instructor_client, [[L("quiz")]])
    client, user = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = post_complete(client, built["lessons"][0])

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == QUIZ_NOT_PASSED
    enrollment = enrollment_for(db_session, user.id, built["course"]["id"])
    row = progress_row(db_session, enrollment["id"], built["lessons"][0])
    assert row is None or row["completed_at"] is None


def test_completing_a_quiz_after_a_failed_attempt_is_409(
    instructor_client, make_client, make_user
):
    """P5.6: a failed attempt does not unlock completion of the quiz lesson."""
    built = build_course(instructor_client, [[L("quiz")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    quiz_lesson = built["lessons"][0]
    fail_quiz(client, quiz_lesson, built["questions"][quiz_lesson])

    response = post_complete(client, quiz_lesson)

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == QUIZ_NOT_PASSED


def test_completing_a_quiz_after_passing_returns_200(
    instructor_client, make_client, make_user
):
    """P5.6: after a passed attempt, completing the quiz lesson returns 200 with completed true."""
    built = build_course(instructor_client, [[L("quiz")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    quiz_lesson = built["lessons"][0]
    pass_quiz(client, quiz_lesson, built["questions"][quiz_lesson])

    response = post_complete(client, quiz_lesson)

    assert response.status_code == 200, response.text
    assert response.json()["completed"] is True
    assert response.json()["is_complete"] is True


def test_completing_requires_enrollment(instructor_client, make_client, make_user):
    """P5.6: a student who has not enrolled gets 403 on complete."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = learner(make_client, make_user)

    response = post_complete(client, built["lessons"][0])

    assert response.status_code == 403, response.text


def test_a_dropped_learner_cannot_complete_lessons(
    instructor_client, make_client, make_user
):
    """P5.6: after a drop, complete gives 403."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    assert delete_enroll(client, built["course"]["id"]).status_code == 204

    response = post_complete(client, built["lessons"][0])

    assert response.status_code == 403, response.text


@pytest.mark.parametrize(
    "staff_fixture", ["instructor_client", "assistant_client", "admin_client"]
)
def test_staff_cannot_complete_lessons(request, instructor_client, staff_fixture):
    """P5.6: owner instructor, assistant and admin get 403 "Only learners can complete lessons"."""
    built = build_course(instructor_client, [[L("text")]])
    staff = request.getfixturevalue(staff_fixture)

    response = post_complete(staff, built["lessons"][0])

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == STAFF_COMPLETE


def test_complete_without_csrf_is_refused(
    instructor_client, make_client, make_user, db_session
):
    """P5.6: POST /lessons/{id}/complete without the CSRF header is refused with 403 and nothing is saved."""
    built = build_course(instructor_client, [[L("text")]])
    client, user = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = client.post(f"/lessons/{built['lessons'][0]}/complete")

    assert response.status_code == 403, response.text
    enrollment = enrollment_for(db_session, user.id, built["course"]["id"])
    row = progress_row(db_session, enrollment["id"], built["lessons"][0])
    assert row is None or row["completed_at"] is None


def test_anonymous_complete_is_401(instructor_client, client):
    """P5.6: a logged-out visitor gets 401 on complete."""
    built = build_course(instructor_client, [[L("text")]])

    response = post_with_csrf(client, f"/lessons/{built['lessons'][0]}/complete")

    assert response.status_code == 401, response.text


def test_anonymous_mark_viewed_is_401(instructor_client, client):
    """P5.5: a logged-out visitor gets 401 on POST /lessons/{id}/view."""
    built = build_course(instructor_client, [[L("text")]])

    response = post_with_csrf(client, f"/lessons/{built['lessons'][0]}/view")

    assert response.status_code == 401, response.text
