"""Helpers for the Phase 4 tests (quizzes: settings, questions, attempts, grading, results).

The quiz app code does not exist yet, so this file records the JSON shapes the tests assume:

  PUT    /lessons/{id}/quiz                          settings -> 200, quiz JSON
  GET    /lessons/{id}/quiz                          settings and questions; is_correct only for managers
  POST   /lessons/{id}/quiz/questions                question -> 201, JSON with "id", "options" [{id, text, is_correct}]
  DELETE /lessons/{id}/quiz/questions/{question_id}  -> 204
  POST   /lessons/{id}/attempts                      start -> 201 (200 when the open attempt is returned again)
  PUT    /attempts/{id}/answers                      {answers: [...]} -> 200
  POST   /attempts/{id}/answers/{question_id}/file   multipart "file" -> 200
  POST   /attempts/{id}/submit                       -> 200 with the result
  GET    /attempts/{id}                              -> 200 with the result
  POST   /attempts/{id}/answers/{answer_id}/grade    {points, feedback} -> 200
  GET    /lessons/{id}/quiz/grading                  essay answers for managers
  GET    /lessons/{id}/attempts/mine                 {attempts: [...], best_percent}
  Clock: app.services.quizzes.now() (tests replace it with set_quiz_clock).
  Size limit: essay_max_bytes, read from the environment variable ESSAY_MAX_BYTES.

Result shape: the result object is body["result"] when that is a dict, otherwise the body itself
(result_of handles both). Grading list items are assumed to carry "id" (answer id), "attempt_id",
"student_name", "question_text", "text", "file_name", "points", "feedback", "graded", "graded_by".

Helpers named new_* assert success and return the JSON.
Helpers named post_*, put_*, get_*, and so on return the raw response, so a test can check a failure status.
App code is imported only inside the functions that need it.
"""

from datetime import UTC, datetime, timedelta

from tests.helpers import csrf_headers, post_with_csrf, utc_now
from tests.phase2_helpers import (
    delete_with_csrf,
    logged_in_client,
    new_course,
    new_section,
    publish_course,
    upload_cover,
)

ESSAY_SMALL_LIMIT = 1024
PDF_SIGNATURE = b"%PDF-1.4\n"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff\xe0"

DEFAULT_SETTINGS = {
    "pass_percent": 60,
    "max_attempts": None,
    "show_answers": False,
    "time_limit_minutes": None,
}


def pdf_essay_bytes():
    """Bytes that start with the PDF signature."""
    return PDF_SIGNATURE + b"0" * 120


def png_essay_bytes():
    """Bytes that start with the PNG signature."""
    return PNG_SIGNATURE + b"0" * 120


def jpeg_essay_bytes():
    """Bytes that start with the JPEG signature."""
    return JPEG_SIGNATURE + b"0" * 120


def opt(text, correct=False):
    """One answer option for a question body."""
    return {"text": text, "is_correct": correct}


def default_options(question_type):
    """A sensible option list for each question type."""
    if question_type == "true_false":
        return [opt("True", True), opt("False", False)]
    if question_type == "essay":
        return []
    return [opt("A", True), opt("B", False)]


def option_id(question, text):
    """Find the id of the option with this text in a question JSON returned by the API."""
    for option in question["options"]:
        if option["text"] == text:
            return option["id"]
    raise AssertionError(f"no option {text!r} in question {question!r}")


def result_of(body):
    """Return the result object from a submit or attempt response (nested under "result", or top level)."""
    inner = body.get("result")
    return inner if isinstance(inner, dict) else body


def parse_deadline(value):
    """Parse an ISO deadline into an aware UTC datetime. Naive values are read as UTC."""
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


# --- course and quiz lesson setup ---


def post_quiz_lesson(client, section_id, title="Quiz 1"):
    """POST a lesson of type quiz (no body needed). Returns the raw response."""
    return post_with_csrf(
        client,
        f"/sections/{section_id}/lessons",
        json={"title": title, "content_type": "quiz"},
    )


def draft_quiz(client, title="Quiz 1"):
    """A draft course with one section and one quiz lesson. Returns (course JSON, lesson JSON)."""
    course = new_course(client)
    section = new_section(client, course["id"])
    response = post_quiz_lesson(client, section["id"], title)
    assert response.status_code == 201, response.text
    return course, response.json()


def draft_quiz_lesson(client, title="Quiz 1"):
    """A draft course with one section and one quiz lesson. Returns the lesson JSON."""
    _, lesson = draft_quiz(client, title)
    return lesson


def put_quiz_settings(client, lesson_id, **overrides):
    """Save quiz settings (defaults are pass 60, unlimited attempts, no time limit). Returns the raw response."""
    body = dict(DEFAULT_SETTINGS)
    body.update(overrides)
    return client.put(
        f"/lessons/{lesson_id}/quiz",
        json=body,
        headers=csrf_headers(client),
    )


def get_quiz(client, lesson_id):
    """GET the quiz (settings and questions). Returns the raw response."""
    return client.get(f"/lessons/{lesson_id}/quiz")


def post_question(
    client, lesson_id, text="Question 1", type="single", points=1, options=None
):
    """Add a question to a quiz. Options default to the usual ones for the type. Returns the raw response."""
    if options is None:
        options = default_options(type)
    return post_with_csrf(
        client,
        f"/lessons/{lesson_id}/quiz/questions",
        json={"text": text, "type": type, "points": points, "options": options},
    )


def new_question(client, lesson_id, **overrides):
    """Add a question and return its JSON. The test fails if the create does not return 201."""
    response = post_question(client, lesson_id, **overrides)
    assert response.status_code == 201, response.text
    return response.json()


def delete_question(client, lesson_id, question_id):
    """Delete one question from a quiz. Returns the raw response."""
    return delete_with_csrf(
        client, f"/lessons/{lesson_id}/quiz/questions/{question_id}"
    )


def build_quiz(instructor_client, questions=(), enroll=None, **settings):
    """A published course with a quiz lesson, saved settings and the given questions.

    Each entry in questions is a dict of keyword arguments for new_question.
    Returns (lesson JSON, list of question JSON in creation order).
    """
    course, lesson = draft_quiz(instructor_client)
    response = put_quiz_settings(instructor_client, lesson["id"], **settings)
    assert response.status_code == 200, response.text
    created = [
        new_question(instructor_client, lesson["id"], **question)
        for question in questions
    ]
    response = upload_cover(instructor_client, course["id"])
    assert response.status_code == 200, response.text
    response = publish_course(instructor_client, course["id"])
    assert response.status_code == 200, response.text
    if enroll is not None:
        # Phase 5: quizzes need an active enrollment for learners.
        response = post_with_csrf(enroll, f"/courses/{course['id']}/enroll")
        assert response.status_code == 201, response.text
    return lesson, created


# --- attempts ---


def post_attempt(client, lesson_id):
    """Start (or resume) an attempt on a quiz. Returns the raw response."""
    return post_with_csrf(client, f"/lessons/{lesson_id}/attempts")


def new_attempt(client, lesson_id):
    """Start an attempt and return its JSON. The test fails if the start does not return 201."""
    response = post_attempt(client, lesson_id)
    assert response.status_code == 201, response.text
    return response.json()


def put_answers(client, attempt_id, answers):
    """Save the answers for an attempt. Returns the raw response."""
    return client.put(
        f"/attempts/{attempt_id}/answers",
        json={"answers": answers},
        headers=csrf_headers(client),
    )


def choice_answer(question, *texts):
    """An answer that picks options by text."""
    return {
        "question_id": question["id"],
        "option_ids": [option_id(question, text) for text in texts],
    }


def text_answer(question, text):
    """An answer to an essay question, typed in."""
    return {"question_id": question["id"], "text": text}


def post_submit(client, attempt_id):
    """Finish an attempt. Returns the raw response."""
    return post_with_csrf(client, f"/attempts/{attempt_id}/submit")


def get_attempt(client, attempt_id):
    """GET one attempt with its result. Returns the raw response."""
    return client.get(f"/attempts/{attempt_id}")


def get_my_attempts(client, lesson_id):
    """GET the caller's attempts on a quiz with best_percent. Returns the raw response."""
    return client.get(f"/lessons/{lesson_id}/attempts/mine")


def upload_essay_file(
    client, attempt_id, question_id, data, content_type, filename="essay.pdf"
):
    """Upload a file as the answer to one essay question, multipart field "file". Returns the raw response."""
    return client.post(
        f"/attempts/{attempt_id}/answers/{question_id}/file",
        files={"file": (filename, data, content_type)},
        headers=csrf_headers(client),
    )


def attempt_and_submit(client, lesson_id, answers):
    """Start, answer and submit one attempt. Returns the result object from the submit response."""
    attempt = new_attempt(client, lesson_id)
    response = put_answers(client, attempt["id"], answers)
    assert response.status_code == 200, response.text
    response = post_submit(client, attempt["id"])
    assert response.status_code == 200, response.text
    return result_of(response.json())


# --- grading ---


def get_grading(client, lesson_id):
    """GET the essay answers waiting for grading on a quiz. Returns the raw response."""
    return client.get(f"/lessons/{lesson_id}/quiz/grading")


def essay_item(manager_client, lesson_id):
    """The only essay item in the grading list. The test fails if there is not exactly one."""
    response = get_grading(manager_client, lesson_id)
    assert response.status_code == 200, response.text
    items = response.json()
    assert len(items) == 1, items
    return items[0]


def post_grade(client, attempt_id, answer_id, points, feedback="Well done."):
    """Grade one essay answer. Returns the raw response."""
    return post_with_csrf(
        client,
        f"/attempts/{attempt_id}/answers/{answer_id}/grade",
        json={"points": points, "feedback": feedback},
    )


def grade_essay(manager_client, lesson_id, points, feedback="Well done."):
    """Grade the only essay of a quiz. The test fails if the grade is not 200."""
    item = essay_item(manager_client, lesson_id)
    response = post_grade(
        manager_client, item["attempt_id"], item["id"], points, feedback
    )
    assert response.status_code == 200, response.text
    return response


def attempt_with_essay(instructor_client, student_client, points=5, **settings):
    """A quiz with one essay, and a student who answered it and submitted.

    Returns (lesson JSON, attempt id, essay question JSON).
    """
    lesson, questions = build_quiz(
        instructor_client,
        [{"text": "Explain photosynthesis.", "type": "essay", "points": points}],
        enroll=student_client,
        **settings,
    )
    attempt = new_attempt(student_client, lesson["id"])
    essay = questions[0]
    response = put_answers(
        student_client, attempt["id"], [text_answer(essay, "Plants use light.")]
    )
    assert response.status_code == 200, response.text
    response = post_submit(student_client, attempt["id"])
    assert response.status_code == 200, response.text
    return lesson, attempt["id"], essay


# --- clock and second student ---


def set_quiz_clock(monkeypatch, minutes_ahead):
    """Move the quiz clock forward, so an attempt's deadline looks passed after the given minutes."""
    monkeypatch.setattr(
        "app.services.quizzes.now",
        lambda: utc_now() + timedelta(minutes=minutes_ahead),
    )


def second_student_client(make_client, make_user):
    """A second student, logged in on a new client. Returns (client, user)."""
    user = make_user(role="student", name="Second Student")
    return logged_in_client(make_client, user), user
