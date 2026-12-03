"""Tests for learner progress on GET /my/courses (P5 progress rules, one edge per test).

Contract these tests assume (tests/phase5_helpers.py lists the endpoints):
- GET /my/courses (any logged-in user): {"courses": [...]}, active enrollments of published courses only.
  Each row: course_id, title, slug, status, progress_percent, completed_required, total_required,
  is_complete, next_lesson_id. Logged out: 401.
- A required text, video_link or file lesson is done when the learner has a completed_at row for it.
- A required quiz lesson is done when the learner has a finalized attempt with result "passed".
- Non-required lessons never count in the totals, but they can still be marked complete.
- total_required = number of required lessons. progress_percent = round(done * 100 / total_required), 0 if none.
- is_complete = total_required > 0 and done == total_required.
- next_lesson_id = first required-not-done lesson in course order (section position, then lesson position).
  If none, the first non-done lesson of any kind. Null when everything is done or the course has no lessons.
"""

from tests.conftest_phase2 import *
from tests.helpers import post_with_csrf
from tests.phase2_helpers import delete_with_csrf
from tests.phase5_helpers import (
    L,
    build_course,
    course_progress,
    delete_enroll,
    enrolled_learner,
    fail_quiz,
    get_my_courses,
    learner,
    new_complete,
    new_enroll,
    pass_quiz,
    post_complete,
    start_quiz_attempt,
)

ROW_KEYS = {
    "course_id",
    "title",
    "slug",
    "status",
    "progress_percent",
    "completed_required",
    "total_required",
    "is_complete",
    "next_lesson_id",
}


# --- listing ---


def test_my_courses_requires_login(client):
    """P5.3: a logged-out visitor gets 401 on GET /my/courses."""
    response = get_my_courses(client)

    assert response.status_code == 401, response.text


def test_my_courses_lists_only_active_enrollments(
    instructor_client, make_client, make_user
):
    """P5.3: the list has the active course and leaves out a dropped one and one never joined."""
    joined = build_course(instructor_client, [[L("text")]], title="Joined Course")
    dropped = build_course(instructor_client, [[L("text")]], title="Dropped Course")
    never = build_course(instructor_client, [[L("text")]], title="Never Joined")
    client, _ = learner(make_client, make_user)
    new_enroll(client, joined["course"]["id"])
    new_enroll(client, dropped["course"]["id"])
    assert delete_enroll(client, dropped["course"]["id"]).status_code == 204

    response = get_my_courses(client)

    assert response.status_code == 200, response.text
    ids = [row["course_id"] for row in response.json()["courses"]]
    assert ids == [joined["course"]["id"]]
    assert never["course"]["id"] not in ids


def test_my_courses_row_has_the_documented_fields(
    instructor_client, make_client, make_user
):
    """P5.3: each row has exactly the documented fields, with the course title and slug and status active."""
    built = build_course(instructor_client, [[L("text")]], title="Fields Course")
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    row = course_progress(client, built["course"]["id"])

    assert set(row) == ROW_KEYS
    assert row["title"] == "Fields Course"
    assert row["slug"] == built["course"]["slug"]
    assert row["status"] == "active"


def test_unpublished_course_is_hidden_from_my_courses(
    instructor_client, make_client, make_user
):
    """P5.3: when the teacher unpublishes a course the learner's active enrollment no longer shows it."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = post_with_csrf(
        instructor_client, f"/courses/{built['course']['id']}/unpublish"
    )
    assert response.status_code == 200, response.text

    ids = [row["course_id"] for row in get_my_courses(client).json()["courses"]]
    assert built["course"]["id"] not in ids


# --- required counting ---


def test_progress_is_zero_before_any_lesson_is_done(
    instructor_client, make_client, make_user
):
    """P5.3: a new enrollment has 0 percent, 0 done, the total of required lessons, and the first lesson next."""
    built = build_course(instructor_client, [[L("text"), L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    row = course_progress(client, built["course"]["id"])

    assert row["progress_percent"] == 0
    assert row["completed_required"] == 0
    assert row["total_required"] == 2
    assert row["is_complete"] is False
    assert row["next_lesson_id"] == built["lessons"][0]


def test_completing_one_of_two_required_lessons_is_50_percent(
    instructor_client, make_client, make_user
):
    """P5.3: one of two required lessons done gives 50 percent and one completed required."""
    built = build_course(instructor_client, [[L("text"), L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    new_complete(client, built["lessons"][0])

    row = course_progress(client, built["course"]["id"])

    assert row["progress_percent"] == 50
    assert row["completed_required"] == 1
    assert row["is_complete"] is False


def test_completing_every_required_lesson_is_100_and_complete(
    instructor_client, make_client, make_user
):
    """P5.3: all required lessons done gives 100 percent, is_complete true and no next lesson."""
    built = build_course(instructor_client, [[L("text"), L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    for lesson_id in built["lessons"]:
        new_complete(client, lesson_id)

    row = course_progress(client, built["course"]["id"])

    assert row["progress_percent"] == 100
    assert row["completed_required"] == 2
    assert row["is_complete"] is True
    assert row["next_lesson_id"] is None


def test_progress_percent_is_rounded_to_a_whole_number(
    instructor_client, make_client, make_user
):
    """P5.3: 1 of 3 is 33 and 2 of 3 is 67 (rounded from 66.67)."""
    built = build_course(instructor_client, [[L("text"), L("text"), L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    new_complete(client, built["lessons"][0])
    assert course_progress(client, built["course"]["id"])["progress_percent"] == 33

    new_complete(client, built["lessons"][1])

    row = course_progress(client, built["course"]["id"])
    assert row["progress_percent"] == 67
    assert isinstance(row["progress_percent"], int)
    assert row["is_complete"] is False


def test_optional_lessons_never_count_in_the_totals(
    instructor_client, make_client, make_user
):
    """P5.3: with one required and two optional lessons, total_required is 1 and completing optional lessons leaves progress at 0."""
    built = build_course(
        instructor_client,
        [[L("text", required=False), L("text", required=False), L("text")]],
    )
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = post_complete(client, built["lessons"][0])
    assert response.status_code == 200, response.text
    new_complete(client, built["lessons"][1])

    row = course_progress(client, built["course"]["id"])
    assert row["total_required"] == 1
    assert row["completed_required"] == 0
    assert row["progress_percent"] == 0
    assert row["is_complete"] is False


def test_video_link_and_file_lessons_count_when_completed(
    instructor_client, make_client, make_user
):
    """P5.3: required video_link and file lessons count as done once completed."""
    built = build_course(
        instructor_client,
        [[L("video_link"), L("file")]],
    )
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    for lesson_id in built["lessons"]:
        new_complete(client, lesson_id)

    row = course_progress(client, built["course"]["id"])

    assert row["completed_required"] == 2
    assert row["progress_percent"] == 100
    assert row["is_complete"] is True


def test_passed_required_quiz_counts_as_done(instructor_client, make_client, make_user):
    """P5.3: a required quiz lesson counts as done after a passed attempt, with no mark-complete needed."""
    built = build_course(instructor_client, [[L("quiz"), L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    quiz_lesson = built["lessons"][0]

    pass_quiz(client, quiz_lesson, built["questions"][quiz_lesson])

    row = course_progress(client, built["course"]["id"])
    assert row["completed_required"] == 1
    assert row["total_required"] == 2
    assert row["progress_percent"] == 50


def test_failed_required_quiz_does_not_count(instructor_client, make_client, make_user):
    """P5.3: a finalized attempt with result failed leaves the required quiz not done."""
    built = build_course(instructor_client, [[L("quiz")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    quiz_lesson = built["lessons"][0]

    fail_quiz(client, quiz_lesson, built["questions"][quiz_lesson])

    row = course_progress(client, built["course"]["id"])
    assert row["completed_required"] == 0
    assert row["progress_percent"] == 0
    assert row["is_complete"] is False


def test_a_pass_after_an_earlier_fail_counts(instructor_client, make_client, make_user):
    """P5.3: one failed attempt followed by a passed attempt makes the quiz done."""
    built = build_course(instructor_client, [[L("quiz")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    quiz_lesson = built["lessons"][0]
    question = built["questions"][quiz_lesson]

    fail_quiz(client, quiz_lesson, question)
    pass_quiz(client, quiz_lesson, question)

    assert course_progress(client, built["course"]["id"])["is_complete"] is True


def test_an_open_quiz_attempt_does_not_count(instructor_client, make_client, make_user):
    """P5.3: an attempt that is still in progress (not finalized) does not make the quiz done."""
    built = build_course(instructor_client, [[L("quiz")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    quiz_lesson = built["lessons"][0]
    start_quiz_attempt(client, quiz_lesson, built["questions"][quiz_lesson])

    row = course_progress(client, built["course"]["id"])

    assert row["completed_required"] == 0
    assert row["progress_percent"] == 0


def test_another_learners_passed_quiz_does_not_count(
    instructor_client, make_client, make_user
):
    """P5.3: a pass by one learner does not count for another learner's progress."""
    built = build_course(instructor_client, [[L("quiz")]])
    quiz_lesson = built["lessons"][0]
    first_client, _ = enrolled_learner(
        make_client, make_user, built["course"]["id"], name="First Learner"
    )
    second_client, _ = enrolled_learner(
        make_client, make_user, built["course"]["id"], name="Second Learner"
    )
    pass_quiz(first_client, quiz_lesson, built["questions"][quiz_lesson])

    assert course_progress(first_client, built["course"]["id"])["is_complete"] is True
    second = course_progress(second_client, built["course"]["id"])
    assert second["completed_required"] == 0
    assert second["is_complete"] is False


def test_progress_is_separate_for_each_learner(
    instructor_client, make_client, make_user
):
    """P5.3: completing lessons is per learner. The other learner's progress stays at zero."""
    built = build_course(instructor_client, [[L("text"), L("text")]])
    first_client, _ = enrolled_learner(
        make_client, make_user, built["course"]["id"], name="First Learner"
    )
    second_client, _ = enrolled_learner(
        make_client, make_user, built["course"]["id"], name="Second Learner"
    )
    new_complete(first_client, built["lessons"][0])

    assert (
        course_progress(first_client, built["course"]["id"])["progress_percent"] == 50
    )
    assert (
        course_progress(second_client, built["course"]["id"])["progress_percent"] == 0
    )


# --- edge cases for the totals ---


def test_course_with_only_optional_lessons_is_never_complete(
    instructor_client, make_client, make_user
):
    """P5.3: with no required lessons, progress is 0, is_complete is false, and the first lesson of any kind is next."""
    built = build_course(
        instructor_client,
        [[L("text", required=False), L("text", required=False)]],
    )
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    row = course_progress(client, built["course"]["id"])

    assert row["total_required"] == 0
    assert row["progress_percent"] == 0
    assert row["is_complete"] is False
    assert row["next_lesson_id"] == built["lessons"][0]


def test_course_with_no_lessons_has_zero_progress_and_no_next_lesson(
    instructor_client, make_client, make_user
):
    """P5.3: a course whose only lesson was deleted shows progress 0, is_complete false and next_lesson_id null."""
    built = build_course(instructor_client, [[L("text")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    response = delete_with_csrf(instructor_client, f"/lessons/{built['lessons'][0]}")
    assert response.status_code == 204, response.text

    row = course_progress(client, built["course"]["id"])

    assert row["total_required"] == 0
    assert row["progress_percent"] == 0
    assert row["is_complete"] is False
    assert row["next_lesson_id"] is None


# --- next lesson ---


def test_next_lesson_follows_section_then_lesson_order(
    instructor_client, make_client, make_user
):
    """P5.3: next_lesson_id moves through the course in order, across sections."""
    built = build_course(
        instructor_client,
        [[L("text"), L("text")], [L("text")]],
    )
    a1, a2, b1 = built["lessons"]
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    assert course_progress(client, built["course"]["id"])["next_lesson_id"] == a1

    new_complete(client, a1)
    assert course_progress(client, built["course"]["id"])["next_lesson_id"] == a2

    new_complete(client, a2)
    assert course_progress(client, built["course"]["id"])["next_lesson_id"] == b1


def test_next_lesson_skips_optional_lessons_while_required_remain(
    instructor_client, make_client, make_user
):
    """P5.3: a required lesson later in the course beats an earlier optional lesson that is not done."""
    built = build_course(
        instructor_client,
        [[L("text", required=False), L("text")]],
    )
    optional, required = built["lessons"]
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    row = course_progress(client, built["course"]["id"])

    assert row["next_lesson_id"] == required
    assert optional != required


def test_next_lesson_falls_back_to_an_optional_lesson_when_required_are_done(
    instructor_client, make_client, make_user
):
    """P5.3: once every required lesson is done, next_lesson_id is the first unfinished optional lesson."""
    built = build_course(
        instructor_client,
        [[L("text", required=False), L("text")]],
    )
    optional, required = built["lessons"]
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    new_complete(client, required)

    row = course_progress(client, built["course"]["id"])

    assert row["is_complete"] is True
    assert row["next_lesson_id"] == optional


def test_next_lesson_is_null_when_every_lesson_is_done(
    instructor_client, make_client, make_user
):
    """P5.3: with every lesson (required and optional) done, next_lesson_id is null."""
    built = build_course(
        instructor_client,
        [[L("text"), L("text", required=False)]],
    )
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])
    for lesson_id in built["lessons"]:
        new_complete(client, lesson_id)

    row = course_progress(client, built["course"]["id"])

    assert row["next_lesson_id"] is None
    assert row["progress_percent"] == 100
