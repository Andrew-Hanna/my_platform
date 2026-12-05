"""Privacy: a student downloads their own data; an admin deletes an account and its personal data (H6.7).

Written before the implementation.
"""

import json

import pytest

from tests.conftest_phase2 import *
from tests.helpers import login, post_with_csrf
from tests.phase4_helpers import (
    build_quiz,
    new_attempt,
    post_submit,
    put_answers,
    text_answer,
    upload_essay_file,
)
from tests.phase5_helpers import (
    L,
    build_course,
    enrolled_learner,
    learner,
    new_complete,
)


def delete_user(client, user_id):
    return post_with_csrf(client, f"/users/{user_id}/delete")


def export_for(client):
    return client.get("/me/export")


# --- export ---------------------------------------------------------------


def test_student_downloads_own_data_as_json_file(
    instructor_client, make_client, make_user
):
    """H6.7: a student can download their own data as a JSON file with a download header."""
    built = build_course(
        instructor_client, [[L("text", "Variables"), L("text", "Loops")]]
    )
    client, user = enrolled_learner(
        make_client, make_user, built["course"]["id"], name="Sam Student"
    )
    new_complete(client, built["lessons"][0])

    response = export_for(client)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert "attachment" in response.headers["content-disposition"]
    data = response.json()
    assert data["profile"]["email"] == user.email
    assert data["profile"]["name"] == "Sam Student"
    assert data["enrollments"][0]["course_title"] == built["course"]["title"]
    completed = [
        item for item in data["lesson_progress"] if item["lesson_title"] == "Variables"
    ]
    assert completed and completed[0]["completed"] is True


def test_export_never_contains_the_password_hash(
    instructor_client, make_client, make_user
):
    """H6.7: the export never includes password data or session tokens."""
    built = build_course(instructor_client, [[L("text", "Intro")]])
    client, _ = enrolled_learner(make_client, make_user, built["course"]["id"])

    response = export_for(client)
    assert response.status_code == 200
    text = json.dumps(response.json())

    assert "password" not in text.lower()
    assert "token" not in text.lower()


def test_export_contains_only_the_callers_data(
    instructor_client, make_client, make_user
):
    """H6.7: one student's export does not include another student's name or email."""
    built = build_course(instructor_client, [[L("text", "Intro")]])
    course_id = built["course"]["id"]
    client, _ = enrolled_learner(make_client, make_user, course_id, name="Ada Keep")
    _, other = enrolled_learner(make_client, make_user, course_id, name="Bob Other")

    response = export_for(client)
    assert response.status_code == 200
    text = json.dumps(response.json())

    assert "Bob Other" not in text
    assert other.email not in text


def test_export_needs_a_logged_in_user(client):
    """H6.7: a logged-out visitor gets 401 for the export."""
    assert export_for(client).status_code == 401


# --- delete ---------------------------------------------------------------


def test_admin_delete_removes_personal_data_and_blocks_old_login(
    instructor_client, make_client, make_user, make_user_admin, db_session
):
    """H6.7: after an admin deletes an account, the name and email are gone, the progress rows are removed, and the old login fails."""
    from app.models import Enrollment, LessonProgress, User

    built = build_course(instructor_client, [[L("text", "Intro")]])
    student_client, student = enrolled_learner(
        make_client, make_user, built["course"]["id"], name="Sam Student"
    )
    new_complete(student_client, built["lessons"][0])
    old_email = student.email
    admin_client = make_user_admin(make_client)

    response = delete_user(admin_client, student.id)

    assert response.status_code == 204
    db_session.expire_all()
    row = db_session.get(User, student.id)
    assert row.name == "Deleted user"
    assert row.email == f"deleted-{student.id}@deleted.invalid"
    assert row.password_hash is None
    assert row.status == "deleted"
    assert db_session.query(Enrollment).filter_by(user_id=student.id).count() == 0
    assert (
        db_session.query(LessonProgress).count() == 0
    )  # only this learner had progress
    assert login(make_client(), old_email).status_code == 401


def test_delete_ends_active_sessions(
    instructor_client, make_client, make_user, make_user_admin
):
    """H6.7: the deleted person's logged-in browser stops working straight away."""
    built = build_course(instructor_client, [[L("text", "Intro")]])
    student_client, student = enrolled_learner(
        make_client, make_user, built["course"]["id"]
    )
    admin_client = make_user_admin(make_client)

    delete_user(admin_client, student.id)

    assert export_for(student_client).status_code == 401


def test_delete_writes_an_audit_row(
    instructor_client, make_client, make_user, make_user_admin, db_session
):
    """H6.7: the deletion is recorded in the audit log, with the admin who did it. The record itself is kept."""
    from app.models import AuditLog

    _, student = learner(make_client, make_user)
    admin_client = make_user_admin(make_client)

    delete_user(admin_client, student.id)

    rows = db_session.query(AuditLog).filter_by(action="user.deleted").all()
    assert len(rows) == 1
    assert rows[0].target_id == str(student.id)


def test_delete_removes_uploaded_essay_files(
    instructor_client, make_client, make_user, make_user_admin, tmp_path
):
    """H6.7: files a student uploaded as essay answers are removed from storage too."""
    from app.adapters.storage import LocalFileStorage, get_file_storage
    from app.main import app

    app.dependency_overrides[get_file_storage] = lambda: LocalFileStorage(tmp_path)
    try:
        student_client, student = learner(make_client, make_user)
        lesson, questions = build_quiz(
            instructor_client,
            [{"text": "Upload your work.", "type": "essay", "points": 5}],
            enroll=student_client,
        )
        files_before_upload = {p for p in tmp_path.rglob("*") if p.is_file()}
        attempt = new_attempt(student_client, lesson["id"])
        essay = questions[0]
        put_answers(student_client, attempt["id"], [text_answer(essay, "See file.")])
        upload = upload_essay_file(
            student_client,
            attempt["id"],
            essay["id"],
            b"%PDF-1.4 data",
            "application/pdf",
        )
        assert upload.status_code in (200, 201), upload.text
        assert post_submit(student_client, attempt["id"]).status_code == 200
        uploaded = {p for p in tmp_path.rglob("*") if p.is_file()} - files_before_upload
        assert len(uploaded) == 1

        admin_client = make_user_admin(make_client)
        assert delete_user(admin_client, student.id).status_code == 204

        remaining = {p for p in tmp_path.rglob("*") if p.is_file()}
        assert uploaded.isdisjoint(remaining)
        assert remaining == files_before_upload
    finally:
        app.dependency_overrides.pop(get_file_storage, None)


def test_student_cannot_delete_an_account(make_client, make_user):
    """H6.7: only admins can delete accounts; a student gets 403."""
    student_client, _ = learner(make_client, make_user)
    _, other = learner(make_client, make_user)

    assert delete_user(student_client, other.id).status_code == 403


def test_instructor_cannot_delete_an_account(make_client, make_user):
    """H6.7: an instructor gets 403 when trying to delete an account."""
    teacher = make_user(role="instructor", email="teacher@example.com")
    client = make_client()
    login(client, teacher.email)
    _, other = learner(make_client, make_user)

    assert delete_user(client, other.id).status_code == 403


def test_admin_cannot_delete_their_own_account(make_client, make_user, make_user_admin):
    """H6.7: an admin cannot delete their own account (409)."""
    admin_client = make_user_admin(make_client)
    me = export_for(admin_client).json()["profile"]["id"]

    response = delete_user(admin_client, me)

    assert response.status_code == 409
    assert response.json()["detail"] == "You cannot delete your own account"


def test_delete_unknown_user_is_404(make_client, make_user_admin):
    """H6.7: deleting an account that does not exist gives 404."""
    admin_client = make_user_admin(make_client)

    response = delete_user(admin_client, 999999)

    assert response.status_code == 404
    assert response.json()["detail"] == "User not found"


def test_instructor_who_owns_a_course_cannot_be_deleted_yet(
    make_client, make_user, make_user_admin
):
    """H6.7: an instructor who still owns a course is not deleted (409). Reassign or unpublish the course first."""
    teacher = make_user(role="instructor", email="owner@example.com")
    teacher_client = make_client()
    login(teacher_client, teacher.email)
    build_course(teacher_client, [[L("text", "Intro")]])
    admin_client = make_user_admin(make_client)

    response = delete_user(admin_client, teacher.id)

    assert response.status_code == 409
    assert "courses" in response.json()["detail"]


@pytest.fixture
def make_user_admin(make_user):
    """Factory: a logged-in admin client. Pass the make_client factory."""

    def _make(make_client_factory):
        admin = make_user(
            role="admin", email=f"admin{id(make_client_factory)}@example.com"
        )
        client = make_client_factory()
        login(client, admin.email)
        return client

    return _make
