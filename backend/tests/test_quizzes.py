"""Tests for quizzes: settings and questions, attempts and deadlines, auto-scoring, essay uploads, grading and results (Q4.1 to Q4.10, essay grading list).

Contract these tests assume (the app code does not exist yet; tests/phase4_helpers.py lists the JSON shapes):
- PUT /lessons/{id}/quiz saves settings (200). A non-quiz lesson, or pass_percent outside 0-100, is 422.
- POST /lessons/{id}/quiz/questions adds a question (201). Option rules are checked with 422.
- Only the instructor owner, an assigned assistant or an admin manage a quiz. Others get 403.
- Students see options without is_correct. Managers see it.
- POST /lessons/{id}/attempts starts an attempt (201). An open attempt is returned again (200).
  With max_attempts reached by submitted attempts, it is 409 "No attempts left".
- Answers and submit after the deadline are 409 "Time is up". Submit then finalizes the attempt with the earlier answers.
- Essay files: PDF, PNG or JPEG are accepted (200). Other types are 415. Over essay_max_bytes is 413.
- Quiz clock: app.services.quizzes.now(). Tests move it with set_quiz_clock.
"""

from datetime import timedelta

import pytest

from tests.conftest_phase2 import *  # phase 2 fixtures: instructor_client, student_client, ...
from tests.helpers import utc_now
from tests.phase2_helpers import new_course, new_lesson, new_section
from tests.phase4_helpers import (
    ESSAY_SMALL_LIMIT,
    attempt_and_submit,
    attempt_with_essay,
    build_quiz,
    choice_answer,
    delete_question,
    draft_quiz_lesson,
    essay_item,
    get_attempt,
    get_grading,
    get_my_attempts,
    get_quiz,
    grade_essay,
    jpeg_essay_bytes,
    new_attempt,
    new_question,
    opt,
    parse_deadline,
    pdf_essay_bytes,
    png_essay_bytes,
    post_attempt,
    post_grade,
    post_question,
    post_submit,
    put_answers,
    put_quiz_settings,
    result_of,
    second_student_client,
    set_quiz_clock,
    text_answer,
    upload_essay_file,
)

MULTIPLE_OPTIONS = [opt("A", True), opt("B", True), opt("C", False)]


@pytest.fixture(autouse=True)
def private_storage(tmp_path):
    """Keep essay files in a temporary folder, never in the real uploads folder. Yields the folder."""
    from app.adapters.storage import LocalFileStorage, get_file_storage
    from app.main import app

    app.dependency_overrides[get_file_storage] = lambda: LocalFileStorage(tmp_path)
    yield tmp_path
    app.dependency_overrides.pop(get_file_storage, None)


@pytest.fixture
def small_essay_limit(monkeypatch):
    """Lower the essay upload limit to ESSAY_SMALL_LIMIT bytes for one test."""
    from app.config import cached_settings

    monkeypatch.setenv("ESSAY_MAX_BYTES", str(ESSAY_SMALL_LIMIT))
    cached_settings.cache_clear()
    yield ESSAY_SMALL_LIMIT
    cached_settings.cache_clear()


def text_lesson(client):
    """A draft course with one section and one lesson of type text. Returns the lesson JSON."""
    course = new_course(client)
    section = new_section(client, course["id"])
    return new_lesson(client, section["id"], content_type="text", body="Words.")


def essay_quiz(instructor_client, points=5, enroll=None, **settings):
    """A published quiz with one essay question. Returns (lesson JSON, essay question JSON)."""
    lesson, questions = build_quiz(
        instructor_client,
        [{"text": "Explain photosynthesis.", "type": "essay", "points": points}],
        enroll=enroll,
        **settings,
    )
    return lesson, questions[0]


def mixed_quiz_attempt(instructor_client, student_client, essay_points, single_answer):
    """A quiz with one single question (1 point, correct option A) and one essay (essay_points).

    The student answers the single question with single_answer and types an essay answer, then submits.
    Returns (lesson JSON, attempt id).
    """
    lesson, questions = build_quiz(
        instructor_client,
        [
            {"text": "Pick A", "type": "single", "points": 1},
            {"text": "Explain.", "type": "essay", "points": essay_points},
        ],
        pass_percent=60,
        enroll=student_client,
    )
    attempt = new_attempt(student_client, lesson["id"])
    response = put_answers(
        student_client,
        attempt["id"],
        [
            choice_answer(questions[0], single_answer),
            text_answer(questions[1], "Plants use light."),
        ],
    )
    assert response.status_code == 200, response.text
    response = post_submit(student_client, attempt["id"])
    assert response.status_code == 200, response.text
    return lesson, attempt["id"]


# --- Q4.1 quiz settings and questions ---


def test_quiz_settings_are_saved_and_returned(instructor_client):
    """Q4.1: PUT saves the settings and GET returns them."""
    lesson = draft_quiz_lesson(instructor_client)

    response = put_quiz_settings(
        instructor_client,
        lesson["id"],
        pass_percent=70,
        max_attempts=2,
        show_answers=True,
        time_limit_minutes=15,
    )

    assert response.status_code == 200, response.text
    saved = get_quiz(instructor_client, lesson["id"]).json()
    assert saved["pass_percent"] == 70
    assert saved["max_attempts"] == 2
    assert saved["show_answers"] is True
    assert saved["time_limit_minutes"] == 15


def test_settings_are_refused_for_a_lesson_that_is_not_a_quiz(instructor_client):
    """Q4.1: a text lesson rejects quiz settings with 422."""
    lesson = text_lesson(instructor_client)

    response = put_quiz_settings(instructor_client, lesson["id"])

    assert response.status_code == 422, response.text


def test_pass_percent_above_100_is_rejected(instructor_client):
    """Q4.1: pass_percent must be between 0 and 100."""
    lesson = draft_quiz_lesson(instructor_client)

    response = put_quiz_settings(instructor_client, lesson["id"], pass_percent=101)

    assert response.status_code == 422, response.text


def test_single_question_with_two_correct_options_is_rejected(instructor_client):
    """Q4.1: a single-answer question needs exactly one correct option."""
    lesson = draft_quiz_lesson(instructor_client)

    response = post_question(
        instructor_client,
        lesson["id"],
        type="single",
        options=[opt("A", True), opt("B", True)],
    )

    assert response.status_code == 422, response.text
    assert "one correct answer" in str(response.json()["detail"]).lower()


def test_multiple_question_with_no_correct_option_is_rejected(instructor_client):
    """Q4.1: a multiple-answer question needs at least one correct option."""
    lesson = draft_quiz_lesson(instructor_client)

    response = post_question(
        instructor_client,
        lesson["id"],
        type="multiple",
        options=[opt("A", False), opt("B", False)],
    )

    assert response.status_code == 422, response.text


def test_true_false_question_with_three_options_is_rejected(instructor_client):
    """Q4.1: a true/false question has exactly two options."""
    lesson = draft_quiz_lesson(instructor_client)

    response = post_question(
        instructor_client,
        lesson["id"],
        type="true_false",
        options=[opt("True", True), opt("False", False), opt("Maybe", False)],
    )

    assert response.status_code == 422, response.text


def test_essay_question_with_options_is_rejected(instructor_client):
    """Q4.1: an essay question has no options."""
    lesson = draft_quiz_lesson(instructor_client)

    response = post_question(
        instructor_client,
        lesson["id"],
        type="essay",
        options=[opt("A", True), opt("B", False)],
    )

    assert response.status_code == 422, response.text


@pytest.mark.parametrize("points", [0, 101])
def test_question_points_outside_1_to_100_are_rejected(instructor_client, points):
    """Q4.1: points must be between 1 and 100."""
    lesson = draft_quiz_lesson(instructor_client)

    response = post_question(instructor_client, lesson["id"], points=points)

    assert response.status_code == 422, response.text


def test_questions_come_back_in_position_order(instructor_client):
    """Q4.1: GET lists the questions in the order they were added."""
    lesson = draft_quiz_lesson(instructor_client)
    for text in ["First", "Second", "Third"]:
        new_question(instructor_client, lesson["id"], text=text)

    response = get_quiz(instructor_client, lesson["id"])

    assert response.status_code == 200, response.text
    assert [q["text"] for q in response.json()["questions"]] == [
        "First",
        "Second",
        "Third",
    ]


def test_student_view_of_quiz_hides_is_correct(instructor_client, student_client):
    """Q4.1: a student sees the options but not which one is correct."""
    lesson, _ = build_quiz(
        instructor_client,
        [{"text": "Capital of France?", "type": "single", "points": 1}],
        enroll=student_client,
    )

    response = get_quiz(student_client, lesson["id"])

    assert response.status_code == 200, response.text
    questions = response.json()["questions"]
    assert len(questions) == 1
    for question in questions:
        for option in question["options"]:
            assert "is_correct" not in option


def test_manager_view_of_quiz_shows_is_correct(instructor_client):
    """Q4.1: the instructor sees which option is correct."""
    lesson, _ = build_quiz(
        instructor_client,
        [{"text": "Capital of France?", "type": "single", "points": 1}],
    )

    response = get_quiz(instructor_client, lesson["id"])

    options = response.json()["questions"][0]["options"]
    assert [option["is_correct"] for option in options] == [True, False]


def test_other_instructor_cannot_save_quiz_settings(
    other_instructor_client, instructor_client
):
    """Q4.1: another instructor gets 403 when saving settings on a quiz they do not own."""
    lesson = draft_quiz_lesson(instructor_client)

    response = put_quiz_settings(other_instructor_client, lesson["id"])

    assert response.status_code == 403, response.text


def test_other_instructor_cannot_add_a_question(
    other_instructor_client, instructor_client
):
    """Q4.1: another instructor gets 403 when adding a question to a quiz they do not own."""
    lesson = draft_quiz_lesson(instructor_client)

    response = post_question(other_instructor_client, lesson["id"])

    assert response.status_code == 403, response.text


def test_student_cannot_save_quiz_settings(instructor_client, student_client):
    """Q4.1: a student gets 403 when saving quiz settings."""
    lesson = draft_quiz_lesson(instructor_client)

    response = put_quiz_settings(student_client, lesson["id"])

    assert response.status_code == 403, response.text


def test_student_cannot_add_a_question(instructor_client, student_client):
    """Q4.1: a student gets 403 when adding a question."""
    lesson = draft_quiz_lesson(instructor_client)

    response = post_question(student_client, lesson["id"])

    assert response.status_code == 403, response.text


def test_deleting_a_question_removes_it_from_the_quiz(instructor_client):
    """Q4.1: DELETE removes the question (204) and GET no longer lists it."""
    lesson = draft_quiz_lesson(instructor_client)
    question = new_question(instructor_client, lesson["id"], text="Remove me")

    response = delete_question(instructor_client, lesson["id"], question["id"])

    assert response.status_code == 204, response.text
    assert get_quiz(instructor_client, lesson["id"]).json()["questions"] == []


# --- Q4.4 starting an attempt ---


def test_start_returns_deadline_ten_minutes_ahead_when_limit_is_ten(
    instructor_client, student_client
):
    """Q4.4: a 10 minute limit gives an in_progress attempt with a deadline 10 minutes ahead."""
    lesson, _ = build_quiz(
        instructor_client, time_limit_minutes=10, enroll=student_client
    )
    before = utc_now()

    response = post_attempt(student_client, lesson["id"])

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "in_progress"
    assert body["deadline"] is not None
    remaining = parse_deadline(body["deadline"]) - before
    assert timedelta(minutes=9) <= remaining <= timedelta(minutes=11)


def test_start_without_time_limit_has_no_deadline(instructor_client, student_client):
    """Q4.4: with no time limit the attempt has no deadline."""
    lesson, _ = build_quiz(instructor_client, enroll=student_client)

    attempt = new_attempt(student_client, lesson["id"])

    assert attempt["deadline"] is None


def test_second_start_returns_the_same_open_attempt(instructor_client, student_client):
    """Q4.4: starting again while an attempt is open returns the same attempt, not a second row."""
    lesson, _ = build_quiz(
        instructor_client, time_limit_minutes=10, enroll=student_client
    )
    first = new_attempt(student_client, lesson["id"])

    response = post_attempt(student_client, lesson["id"])

    assert response.status_code == 200, response.text
    assert response.json()["id"] == first["id"]


def test_start_is_refused_when_no_attempts_are_left(instructor_client, student_client):
    """Q4.4: with max_attempts 1, a start after a submitted attempt is 409 "No attempts left"."""
    lesson, _ = build_quiz(instructor_client, max_attempts=1, enroll=student_client)
    first = new_attempt(student_client, lesson["id"])
    assert post_submit(student_client, first["id"]).status_code == 200

    response = post_attempt(student_client, lesson["id"])

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "No attempts left"


# --- Q4.5 deadlines ---


def test_answers_saved_after_the_deadline_are_refused(
    instructor_client, student_client, monkeypatch
):
    """Q4.5: saving answers after the deadline is 409 "Time is up"."""
    lesson, questions = build_quiz(
        instructor_client,
        [{"text": "Pick A", "type": "single", "points": 1}],
        time_limit_minutes=10,
        enroll=student_client,
    )
    attempt = new_attempt(student_client, lesson["id"])
    set_quiz_clock(monkeypatch, minutes_ahead=11)

    response = put_answers(
        student_client, attempt["id"], [choice_answer(questions[0], "A")]
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "Time is up"


def test_submit_after_the_deadline_finalizes_with_earlier_answers(
    instructor_client, student_client, monkeypatch
):
    """Q4.5: submit after the deadline is 409 "Time is up", and the attempt is finalized with the answers saved in time."""
    lesson, questions = build_quiz(
        instructor_client,
        [{"text": "Pick A", "type": "single", "points": 1}],
        time_limit_minutes=10,
        enroll=student_client,
    )
    attempt = new_attempt(student_client, lesson["id"])
    response = put_answers(
        student_client, attempt["id"], [choice_answer(questions[0], "A")]
    )
    assert response.status_code == 200, response.text
    set_quiz_clock(monkeypatch, minutes_ahead=11)

    response = post_submit(student_client, attempt["id"])

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "Time is up"
    body = get_attempt(student_client, attempt["id"]).json()
    assert result_of(body)["status"] == "submitted"
    assert result_of(body)["auto_score"] == 1


def test_in_progress_attempt_past_deadline_is_finalized_on_read(
    instructor_client, student_client, monkeypatch
):
    """Q4.5: reading an in-progress attempt after its deadline finalizes it."""
    lesson, _ = build_quiz(
        instructor_client,
        [{"text": "Pick A", "type": "single", "points": 1}],
        time_limit_minutes=10,
        enroll=student_client,
    )
    attempt = new_attempt(student_client, lesson["id"])
    set_quiz_clock(monkeypatch, minutes_ahead=11)

    response = get_attempt(student_client, attempt["id"])

    assert response.status_code == 200, response.text
    assert result_of(response.json())["status"] == "submitted"


# --- Q4.6 auto-scoring ---


def test_single_correct_option_scores_full_points(instructor_client, student_client):
    """Q4.6: the one correct option of a single question scores the full points."""
    lesson, questions = build_quiz(
        instructor_client,
        [{"text": "Pick A", "type": "single", "points": 4}],
        enroll=student_client,
    )

    result = attempt_and_submit(
        student_client, lesson["id"], [choice_answer(questions[0], "A")]
    )

    assert result["auto_score"] == 4


def test_single_wrong_option_scores_zero(instructor_client, student_client):
    """Q4.6: a wrong option for a single question scores 0."""
    lesson, questions = build_quiz(
        instructor_client,
        [{"text": "Pick A", "type": "single", "points": 4}],
        enroll=student_client,
    )

    result = attempt_and_submit(
        student_client, lesson["id"], [choice_answer(questions[0], "B")]
    )

    assert result["auto_score"] == 0


def test_multiple_all_correct_options_score_full_points(
    instructor_client, student_client
):
    """Q4.6: selecting every correct option of a multiple question scores the full points."""
    lesson, questions = build_quiz(
        instructor_client,
        [
            {
                "text": "Pick all",
                "type": "multiple",
                "points": 4,
                "options": MULTIPLE_OPTIONS,
            }
        ],
        enroll=student_client,
    )

    result = attempt_and_submit(
        student_client, lesson["id"], [choice_answer(questions[0], "A", "B")]
    )

    assert result["auto_score"] == 4


def test_multiple_partial_selection_scores_zero(instructor_client, student_client):
    """Q4.6: selecting only some of the correct options of a multiple question scores 0."""
    lesson, questions = build_quiz(
        instructor_client,
        [
            {
                "text": "Pick all",
                "type": "multiple",
                "points": 4,
                "options": MULTIPLE_OPTIONS,
            }
        ],
        enroll=student_client,
    )

    result = attempt_and_submit(
        student_client, lesson["id"], [choice_answer(questions[0], "A")]
    )

    assert result["auto_score"] == 0


def test_multiple_with_an_extra_wrong_option_scores_zero(
    instructor_client, student_client
):
    """Q4.6: selecting all correct options plus a wrong one scores 0."""
    lesson, questions = build_quiz(
        instructor_client,
        [
            {
                "text": "Pick all",
                "type": "multiple",
                "points": 4,
                "options": MULTIPLE_OPTIONS,
            }
        ],
        enroll=student_client,
    )

    result = attempt_and_submit(
        student_client, lesson["id"], [choice_answer(questions[0], "A", "B", "C")]
    )

    assert result["auto_score"] == 0


def test_true_false_correct_answer_scores_full_points(
    instructor_client, student_client
):
    """Q4.6: the correct true/false answer scores the full points."""
    lesson, questions = build_quiz(
        instructor_client,
        [
            {
                "text": "The sky is blue.",
                "type": "true_false",
                "points": 3,
                "options": [opt("True", True), opt("False", False)],
            }
        ],
        enroll=student_client,
    )

    result = attempt_and_submit(
        student_client, lesson["id"], [choice_answer(questions[0], "True")]
    )

    assert result["auto_score"] == 3


def test_true_false_wrong_answer_scores_zero(instructor_client, student_client):
    """Q4.6: the wrong true/false answer scores 0."""
    lesson, questions = build_quiz(
        instructor_client,
        [
            {
                "text": "The sky is blue.",
                "type": "true_false",
                "points": 3,
                "options": [opt("True", True), opt("False", False)],
            }
        ],
        enroll=student_client,
    )

    result = attempt_and_submit(
        student_client, lesson["id"], [choice_answer(questions[0], "False")]
    )

    assert result["auto_score"] == 0


def test_essay_gives_no_automatic_points(instructor_client, student_client):
    """Q4.6: an essay is never scored automatically, even with text in it."""
    lesson, essay = essay_quiz(instructor_client, enroll=student_client)

    result = attempt_and_submit(
        student_client, lesson["id"], [text_answer(essay, "A long answer.")]
    )

    assert result["auto_score"] == 0


# --- Q4.7 best attempt ---


def test_best_percent_is_the_higher_of_two_attempts(instructor_client, student_client):
    """Q4.7: with two allowed attempts, best_percent is the higher score, even when the first attempt was the best."""
    lesson, questions = build_quiz(
        instructor_client,
        [{"text": "Pick A", "type": "single", "points": 1}],
        max_attempts=2,
        enroll=student_client,
    )
    attempt_and_submit(student_client, lesson["id"], [choice_answer(questions[0], "A")])
    attempt_and_submit(student_client, lesson["id"], [choice_answer(questions[0], "B")])

    response = get_my_attempts(student_client, lesson["id"])

    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["attempts"]) == 2
    assert body["best_percent"] == 100


# --- Q4.8 essay file uploads ---


def test_pdf_essay_file_is_accepted(instructor_client, student_client):
    """Q4.8: a PDF uploaded as an essay answer is saved (200)."""
    lesson, essay = essay_quiz(instructor_client, enroll=student_client)
    attempt = new_attempt(student_client, lesson["id"])

    response = upload_essay_file(
        student_client, attempt["id"], essay["id"], pdf_essay_bytes(), "application/pdf"
    )

    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    ("data", "content_type", "filename"),
    [
        (png_essay_bytes(), "image/png", "page.png"),
        (jpeg_essay_bytes(), "image/jpeg", "page.jpg"),
    ],
)
def test_image_essay_file_is_accepted(
    instructor_client, student_client, data, content_type, filename
):
    """Q4.8: a PNG or JPEG image uploaded as an essay answer is saved (200)."""
    lesson, essay = essay_quiz(instructor_client, enroll=student_client)
    attempt = new_attempt(student_client, lesson["id"])

    response = upload_essay_file(
        student_client,
        attempt["id"],
        essay["id"],
        data,
        content_type,
        filename=filename,
    )

    assert response.status_code == 200, response.text


def test_text_essay_file_is_rejected_with_415(instructor_client, student_client):
    """Q4.8: a text file as an essay answer is refused with 415 and the PDF-or-image message."""
    lesson, essay = essay_quiz(instructor_client, enroll=student_client)
    attempt = new_attempt(student_client, lesson["id"])

    response = upload_essay_file(
        student_client,
        attempt["id"],
        essay["id"],
        b"Just some notes, not a PDF.",
        "text/plain",
        filename="notes.txt",
    )

    assert response.status_code == 415, response.text
    assert response.json()["detail"] == "Only PDF or image files are allowed"


def test_essay_file_over_the_limit_is_rejected_with_413(
    instructor_client, student_client, small_essay_limit
):
    """Q4.8: a file over essay_max_bytes is refused with 413."""
    lesson, essay = essay_quiz(instructor_client, enroll=student_client)
    attempt = new_attempt(student_client, lesson["id"])
    too_big = pdf_essay_bytes() + b"0" * small_essay_limit

    response = upload_essay_file(
        student_client, attempt["id"], essay["id"], too_big, "application/pdf"
    )

    assert response.status_code == 413, response.text


def test_student_cannot_upload_to_another_students_attempt(
    instructor_client, student_client, make_client, make_user
):
    """Q4.8: uploading to an attempt that belongs to someone else is 404."""
    lesson, essay = essay_quiz(instructor_client, enroll=student_client)
    attempt = new_attempt(student_client, lesson["id"])
    other_client, _ = second_student_client(make_client, make_user)

    response = upload_essay_file(
        other_client, attempt["id"], essay["id"], pdf_essay_bytes(), "application/pdf"
    )

    assert response.status_code == 404, response.text


# --- Q4.9 grading ---


def test_manager_grade_within_range_is_saved(
    instructor_client, student_client, instructor
):
    """Q4.9: grading an essay within its points is 200, and the feedback and grader are saved."""
    lesson, attempt_id, _ = attempt_with_essay(instructor_client, student_client)
    item = essay_item(instructor_client, lesson["id"])

    response = post_grade(
        instructor_client, attempt_id, item["id"], points=4, feedback="Good structure."
    )

    assert response.status_code == 200, response.text
    graded = essay_item(instructor_client, lesson["id"])
    assert graded["graded"] is True
    assert graded["feedback"] == "Good structure."
    assert graded["graded_by"] == instructor.id


@pytest.mark.parametrize("points", [-1, 6])
def test_grade_outside_the_question_points_is_rejected(
    instructor_client, student_client, points
):
    """Q4.9: a grade below 0 or above the question's points (5) is 422."""
    lesson, attempt_id, _ = attempt_with_essay(
        instructor_client, student_client, points=5
    )
    item = essay_item(instructor_client, lesson["id"])

    response = post_grade(instructor_client, attempt_id, item["id"], points=points)

    assert response.status_code == 422, response.text


def test_student_cannot_grade_an_essay(instructor_client, student_client):
    """Q4.9: a student gets 403 when grading."""
    lesson, attempt_id, _ = attempt_with_essay(instructor_client, student_client)
    item = essay_item(instructor_client, lesson["id"])

    response = post_grade(student_client, attempt_id, item["id"], points=3)

    assert response.status_code == 403, response.text


def test_other_instructor_cannot_grade_an_essay_of_another_quiz(
    instructor_client, student_client, other_instructor_client
):
    """Q4.9: grading an essay on a quiz the grader cannot manage is 403."""
    lesson, attempt_id, _ = attempt_with_essay(instructor_client, student_client)
    item = essay_item(instructor_client, lesson["id"])

    response = post_grade(other_instructor_client, attempt_id, item["id"], points=3)

    assert response.status_code == 403, response.text


def test_essay_grading_list_is_for_the_manager_only(
    instructor_client, student_client, other_instructor_client
):
    """Q4.9: the manager sees the essay waiting for grading; a student and another instructor get 403."""
    lesson, _, _ = attempt_with_essay(instructor_client, student_client)

    manager = get_grading(instructor_client, lesson["id"])
    student = get_grading(student_client, lesson["id"])
    other = get_grading(other_instructor_client, lesson["id"])

    assert manager.status_code == 200, manager.text
    item = manager.json()[0]
    assert item["student_name"] == "Sam Student"
    assert item["question_text"] == "Explain photosynthesis."
    assert item["graded"] is False
    assert student.status_code == 403, student.text
    assert other.status_code == 403, other.text


# --- Q4.10 results ---


def test_ungraded_essay_gives_a_partial_result_with_no_pass_or_fail(
    instructor_client, student_client
):
    """Q4.10: with an essay not yet graded, the result is partial, manual_score is null, and no pass or fail appears."""
    _lesson, attempt_id = mixed_quiz_attempt(
        instructor_client, student_client, essay_points=1, single_answer="A"
    )

    response = get_attempt(student_client, attempt_id)

    assert response.status_code == 200, response.text
    assert result_of(response.json())["result"] == "partial"
    assert result_of(response.json())["manual_score"] is None
    assert "passed" not in response.text
    assert "failed" not in response.text


def test_graded_essay_gives_a_passed_result_with_the_total(
    instructor_client, student_client
):
    """Q4.10: once every essay is graded, a score at or above the pass mark is passed, and the total is shown."""
    lesson, attempt_id = mixed_quiz_attempt(
        instructor_client, student_client, essay_points=1, single_answer="A"
    )
    grade_essay(instructor_client, lesson["id"], points=1)

    body = get_attempt(student_client, attempt_id).json()

    assert result_of(body)["result"] == "passed"
    assert result_of(body)["total_points"] == 2


def test_graded_essay_below_the_pass_mark_gives_a_failed_result(
    instructor_client, student_client
):
    """Q4.10: once every essay is graded, a score below the pass mark is failed."""
    lesson, attempt_id = mixed_quiz_attempt(
        instructor_client, student_client, essay_points=1, single_answer="A"
    )
    grade_essay(instructor_client, lesson["id"], points=0)

    body = get_attempt(student_client, attempt_id).json()

    assert result_of(body)["result"] == "failed"
    assert result_of(body)["total_points"] == 2


def test_percent_exactly_at_the_pass_mark_passes(instructor_client, student_client):
    """Q4.10: a score exactly equal to pass_percent passes (one of two single questions right = 50%)."""
    lesson, questions = build_quiz(
        instructor_client,
        [
            {"text": "Pick A", "type": "single", "points": 1},
            {"text": "Pick A", "type": "single", "points": 1},
        ],
        pass_percent=50,
        enroll=student_client,
    )

    result = attempt_and_submit(
        student_client,
        lesson["id"],
        [choice_answer(questions[0], "A"), choice_answer(questions[1], "B")],
    )

    assert result["result"] == "passed"
