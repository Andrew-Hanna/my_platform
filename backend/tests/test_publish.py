"""Tests for publishing and unpublishing a course (C2.8, D1, D4)."""

from tests.conftest_phase2 import *
from tests.helpers import post_with_csrf
from tests.phase2_helpers import (
    make_ready_course,
    new_course,
    new_lesson,
    new_section,
    post_staff,
    publish_course,
    upload_cover,
)


def test_new_course_starts_as_draft(instructor_client):
    """D1: a new course is a draft until it is published."""
    course = new_course(instructor_client)

    assert course["status"] == "draft"


def test_publish_without_lessons_is_422(instructor_client):
    """C2.8 and D4: a course with no lesson cannot be published."""
    course = new_course(instructor_client)
    upload_cover(instructor_client, course["id"])

    response = publish_course(instructor_client, course["id"])

    assert response.status_code == 422
    assert response.json()["detail"] == "Add at least one lesson before publishing"


def test_publish_without_a_cover_is_422(instructor_client):
    """C2.8 and D4: a course with no cover image cannot be published."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])
    new_lesson(instructor_client, section["id"])

    response = publish_course(instructor_client, course["id"])

    assert response.status_code == 422
    assert response.json()["detail"] == "Add a cover image before publishing"


def test_owner_publishes_a_course_with_a_lesson_and_cover(
    instructor_client, db_session
):
    """C2.8: once a lesson and cover exist, the owner can publish and published_at is set."""
    from app.models import Course

    course = make_ready_course(instructor_client)

    response = publish_course(instructor_client, course["id"])

    assert response.status_code == 200
    assert response.json()["status"] == "published"
    db_session.expire_all()
    assert db_session.get(Course, course["id"]).published_at is not None


def test_admin_can_publish_a_course(instructor_client, admin_client):
    """C2.8: an admin may publish a course owned by an instructor."""
    course = make_ready_course(instructor_client)

    response = publish_course(admin_client, course["id"])

    assert response.status_code == 200


def test_assistant_cannot_publish(instructor_client, assistant, assistant_client):
    """C2.8: an assistant gets 403 when publishing, even on an assigned course."""
    course = make_ready_course(instructor_client)
    assert post_staff(instructor_client, course["id"], assistant.id).status_code == 201

    response = publish_course(assistant_client, course["id"])

    assert response.status_code == 403


def test_student_cannot_publish(instructor_client, student_client):
    """C2.8: a student gets 403 when publishing."""
    course = make_ready_course(instructor_client)

    response = publish_course(student_client, course["id"])

    assert response.status_code == 403


def test_unpublish_sets_the_course_back_to_draft(instructor_client):
    """C2.8: unpublish changes a published course back to draft."""
    course = make_ready_course(instructor_client)
    assert publish_course(instructor_client, course["id"]).status_code == 200

    response = post_with_csrf(instructor_client, f"/courses/{course['id']}/unpublish")

    assert response.status_code == 200
    assert response.json()["status"] == "draft"


def test_assistant_cannot_unpublish(instructor_client, assistant, assistant_client):
    """C2.8: only the owner or an admin can unpublish, so an assistant gets 403."""
    course = make_ready_course(instructor_client)
    assert post_staff(instructor_client, course["id"], assistant.id).status_code == 201
    assert publish_course(instructor_client, course["id"]).status_code == 200

    response = post_with_csrf(assistant_client, f"/courses/{course['id']}/unpublish")

    assert response.status_code == 403
