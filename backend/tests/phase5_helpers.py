"""Helpers for the Phase 5 tests (learning: enrollment, progress, player, admin users and settings, overview, reports).

Course data is built through the API (phase 2 and phase 4 helpers), so each test reads like a user's steps.
Rows in the new tables (enrollments, lesson_progress, audit_log, platform_settings) are read with raw SQL,
so the tests do not depend on model class names.

Contract these helpers assume (tests/phase5 test files list the details):
  POST   /courses/{id}/enroll                  student -> 201 {course_id, status}
  DELETE /courses/{id}/enroll                  student -> 204
  GET    /my/courses                           -> {courses: [...]}
  GET    /courses/{id}/player                  -> {course, progress_percent, is_complete, next_lesson_id, sections}
  GET    /lessons/{id}/view                    -> lesson with body, completed, previous/next ids
  POST   /lessons/{id}/view                    -> 204
  POST   /lessons/{id}/complete                -> 200 {lesson_id, completed, progress_percent, is_complete}
  GET    /admin/users, PATCH /admin/users/{id}/role, GET|PUT /admin/settings, GET /admin/overview
  GET    /courses/{id}/reports/summary, GET /courses/{id}/reports/progress.csv

Helpers named new_* assert success and return the JSON.
Helpers named post_*, get_*, put_*, delete_* and so on return the raw response.
App code is imported only inside the functions that need it.
"""

import csv
import io
import json

from sqlalchemy import text

from tests.helpers import csrf_headers, post_with_csrf, utc_now
from tests.phase2_helpers import (
    delete_with_csrf,
    logged_in_client,
    new_course,
    new_section,
    patch_with_csrf,
    publish_course,
    upload_cover,
)
from tests.phase4_helpers import (
    attempt_and_submit,
    choice_answer,
    new_attempt,
    new_question,
    put_answers,
    put_quiz_settings,
)

VIDEO_URL = "https://www.youtube.com/watch?v=abc123"
FILE_KEY = "uploads/intro-slides.pdf"
LESSON_BODIES = {
    "text": "Lesson body",
    "video_link": VIDEO_URL,
    "file": FILE_KEY,
}
EXPECTED_LOCKED = "Enroll in this course to see its lessons"
EXPECTED_QUIZ_LOCKED = "Enroll in this course to take this quiz"


# --- course building ---


def L(kind, title=None, required=True):
    """A lesson spec for build_course: kind is text, video_link, file or quiz."""
    return {"kind": kind, "title": title, "required": required}


def _create_lesson(client, section_id, kind, title, required):
    """POST one lesson with its content and required flag. Returns the lesson JSON."""
    body = {"title": title, "content_type": kind, "is_required": required}
    if kind in LESSON_BODIES:
        body["body"] = LESSON_BODIES[kind]
    response = post_with_csrf(client, f"/sections/{section_id}/lessons", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def build_course(instructor_client, sections, title="Intro to Python"):
    """A published course. sections is a list of lists of L(...) specs, one inner list per section.

    Quiz lessons get default settings (pass 60) and one single-choice question ("Capital?"),
    where option "A" is correct and "B" is wrong.

    Returns a dict with:
      course        the course JSON from create
      sections      section ids in course order
      lessons       lesson ids in course order (section position, then lesson position)
      questions     {lesson_id: question JSON} for quiz lessons
      quizzes       {lesson_id: quiz id} for quiz lessons
    """
    course = new_course(instructor_client, title=title)
    section_ids = []
    lesson_ids = []
    questions = {}
    quizzes = {}
    counter = 0
    for index, specs in enumerate(sections, start=1):
        section = new_section(instructor_client, course["id"], title=f"Week {index}")
        section_ids.append(section["id"])
        for spec in specs:
            counter += 1
            name = spec["title"] or f"Lesson {counter}"
            if spec["kind"] == "quiz":
                lesson = _create_lesson_quiz(instructor_client, section["id"], name)
                lesson_ids.append(lesson["id"])
                settings = put_quiz_settings(instructor_client, lesson["id"])
                assert settings.status_code == 200, settings.text
                quizzes[lesson["id"]] = settings.json()["id"]
                questions[lesson["id"]] = new_question(
                    instructor_client, lesson["id"], text="Capital?"
                )
            else:
                lesson = _create_lesson(
                    instructor_client,
                    section["id"],
                    spec["kind"],
                    name,
                    spec["required"],
                )
                lesson_ids.append(lesson["id"])
    response = upload_cover(instructor_client, course["id"])
    assert response.status_code == 200, response.text
    response = publish_course(instructor_client, course["id"])
    assert response.status_code == 200, response.text
    return {
        "course": course,
        "sections": section_ids,
        "lessons": lesson_ids,
        "questions": questions,
        "quizzes": quizzes,
    }


def _create_lesson_quiz(client, section_id, title):
    """POST a quiz lesson (no body). Returns the lesson JSON."""
    response = post_with_csrf(
        client,
        f"/sections/{section_id}/lessons",
        json={"title": title, "content_type": "quiz"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def draft_course(instructor_client, specs, title="Draft Course"):
    """A draft course (never published) with one section of text, video or file lessons.

    specs is a list of L(...) specs with kind text, video_link or file. Returns (course JSON, lesson ids).
    """
    course = new_course(instructor_client, title=title)
    section = new_section(instructor_client, course["id"])
    lesson_ids = []
    for number, spec in enumerate(specs, start=1):
        lesson = _create_lesson(
            instructor_client,
            section["id"],
            spec["kind"],
            spec["title"] or f"Draft lesson {number}",
            spec["required"],
        )
        lesson_ids.append(lesson["id"])
    return course, lesson_ids


def learner(make_client, make_user, name="Sam Student"):
    """A new student, logged in on a new client. Returns (client, user)."""
    user = make_user(role="student", name=name)
    return logged_in_client(make_client, user), user


def enrolled_learner(make_client, make_user, course_id, name="Sam Student"):
    """A new student who has enrolled in the course. Returns (client, user)."""
    client, user = learner(make_client, make_user, name=name)
    response = post_enroll(client, course_id)
    assert response.status_code == 201, response.text
    return client, user


def pass_quiz(client, lesson_id, question):
    """Start, answer correctly and submit one attempt. The test fails if the result is not passed."""
    result = attempt_and_submit(client, lesson_id, [choice_answer(question, "A")])
    assert result["result"] == "passed", result
    return result


def fail_quiz(client, lesson_id, question):
    """Start, answer wrongly and submit one attempt. The test fails if the result is not failed."""
    result = attempt_and_submit(client, lesson_id, [choice_answer(question, "B")])
    assert result["result"] == "failed", result
    return result


def start_quiz_attempt(client, lesson_id, question):
    """Start an attempt and answer it, but do not submit it. Returns the attempt id."""
    attempt = new_attempt(client, lesson_id)
    response = put_answers(client, attempt["id"], [choice_answer(question, "A")])
    assert response.status_code == 200, response.text
    return attempt["id"]


# --- learner endpoints ---


def post_enroll(client, course_id):
    """POST /courses/{id}/enroll with a CSRF header. Returns the raw response."""
    return post_with_csrf(client, f"/courses/{course_id}/enroll")


def new_enroll(client, course_id):
    """Enroll and return the JSON. The test fails if the enroll does not return 201."""
    response = post_enroll(client, course_id)
    assert response.status_code == 201, response.text
    return response.json()


def delete_enroll(client, course_id):
    """DELETE /courses/{id}/enroll (unenroll) with a CSRF header. Returns the raw response."""
    return delete_with_csrf(client, f"/courses/{course_id}/enroll")


def get_my_courses(client):
    """GET /my/courses. Returns the raw response."""
    return client.get("/my/courses")


def get_player(client, course_id):
    """GET /courses/{id}/player. Returns the raw response."""
    return client.get(f"/courses/{course_id}/player")


def get_lesson_view(client, lesson_id):
    """GET /lessons/{id}/view. Returns the raw response."""
    return client.get(f"/lessons/{lesson_id}/view")


def post_view(client, lesson_id):
    """POST /lessons/{id}/view (marks the lesson as viewed) with a CSRF header. Returns the raw response."""
    return post_with_csrf(client, f"/lessons/{lesson_id}/view")


def post_complete(client, lesson_id):
    """POST /lessons/{id}/complete with a CSRF header. Returns the raw response."""
    return post_with_csrf(client, f"/lessons/{lesson_id}/complete")


def new_complete(client, lesson_id):
    """Mark a lesson complete and return the JSON. The test fails if the response is not 200."""
    response = post_complete(client, lesson_id)
    assert response.status_code == 200, response.text
    return response.json()


def course_progress(client, course_id):
    """The learner's own row for one course, from GET /my/courses. The test fails if it is missing."""
    response = get_my_courses(client)
    assert response.status_code == 200, response.text
    for row in response.json()["courses"]:
        if row["course_id"] == course_id:
            return row
    raise AssertionError(f"course {course_id} is not in /my/courses")


# --- admin endpoints ---


def get_admin_users(client, **params):
    """GET /admin/users with query parameters. Returns the raw response."""
    return client.get("/admin/users", params=params)


def patch_role(client, user_id, role):
    """PATCH /admin/users/{id}/role with a CSRF header. Returns the raw response."""
    return patch_with_csrf(client, f"/admin/users/{user_id}/role", {"role": role})


def get_admin_settings(client):
    """GET /admin/settings. Returns the raw response."""
    return client.get("/admin/settings")


def put_admin_settings(client, recording_access_days, invite_days):
    """PUT /admin/settings with a CSRF header. Returns the raw response."""
    return client.put(
        "/admin/settings",
        json={
            "recording_access_days": recording_access_days,
            "invite_days": invite_days,
        },
        headers=csrf_headers(client),
    )


def get_overview(client):
    """GET /admin/overview. Returns the raw response."""
    return client.get("/admin/overview")


# --- reports ---


def get_summary(client, course_id):
    """GET /courses/{id}/reports/summary. Returns the raw response."""
    return client.get(f"/courses/{course_id}/reports/summary")


def get_progress_csv(client, course_id):
    """GET /courses/{id}/reports/progress.csv. Returns the raw response."""
    return client.get(f"/courses/{course_id}/reports/progress.csv")


def csv_rows(response):
    """Parse the CSV body of a response into a list of rows (each a list of strings).

    The UTF-8 byte order mark that Excel needs is removed first.
    """
    return list(csv.reader(io.StringIO(response.text.lstrip("\ufeff"))))


# --- database rows (raw SQL, so no model names are needed) ---


def _rows(db_session, sql, params):
    """Run a read-only query and return a list of dict rows with the latest committed data."""
    db_session.commit()
    result = db_session.execute(text(sql), params).mappings().all()
    return [dict(row) for row in result]


def enrollment_rows(db_session, user_id, course_id):
    """Every enrollments row for one learner and course, oldest first."""
    return _rows(
        db_session,
        "SELECT id, user_id, course_id, status, enrolled_at FROM enrollments "
        "WHERE user_id = :user_id AND course_id = :course_id ORDER BY id",
        {"user_id": user_id, "course_id": course_id},
    )


def enrollment_for(db_session, user_id, course_id):
    """The one enrollments row for a learner and course. The test fails if there is not exactly one."""
    rows = enrollment_rows(db_session, user_id, course_id)
    assert len(rows) == 1, rows
    return rows[0]


def progress_row(db_session, enrollment_id, lesson_id):
    """The lesson_progress row for one enrollment and lesson, or None."""
    rows = _rows(
        db_session,
        "SELECT id, enrollment_id, lesson_id, completed_at, last_viewed_at "
        "FROM lesson_progress WHERE enrollment_id = :enrollment_id AND lesson_id = :lesson_id",
        {"enrollment_id": enrollment_id, "lesson_id": lesson_id},
    )
    return rows[0] if rows else None


def audit_rows(db_session, action=None):
    """Audit log rows, oldest first. With action, only rows with that action."""
    sql = (
        "SELECT id, actor_id, action, target_type, target_id, meta, created_at "
        "FROM audit_log"
    )
    params = {}
    if action is not None:
        sql += " WHERE action = :action"
        params["action"] = action
    sql += " ORDER BY id"
    rows = _rows(db_session, sql, params)
    for row in rows:
        if isinstance(row["meta"], str):
            row["meta"] = json.loads(row["meta"])
    return rows


def platform_setting(db_session, key):
    """The stored value of one platform_settings row, or None when there is none."""
    rows = _rows(
        db_session,
        "SELECT value FROM platform_settings WHERE key = :key",
        {"key": key},
    )
    return rows[0]["value"] if rows else None


def bulk_users(db_session, count, role="student", prefix="bulk"):
    """Insert count users straight into the database (no passwords, so no hashing cost). Returns the list."""
    from app.models import User

    users = [
        User(
            name=f"{prefix.title()} Learner {number:03d}",
            email=f"{prefix}{number}@example.com",
            role=role,
            status="active",
            password_hash=None,
            created_at=utc_now(),
        )
        for number in range(1, count + 1)
    ]
    db_session.add_all(users)
    db_session.commit()
    return users
