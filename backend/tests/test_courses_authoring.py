"""Tests for course create and update, and for assigning assistants (C2.2, C2.3)."""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.conftest_phase2 import *
from tests.phase2_helpers import (
    make_category,
    make_course_row,
    new_course,
    patch_with_csrf,
    post_course,
    post_staff,
)

# --- C2.2: the Course and CourseStaff tables ---


def test_course_row_keeps_its_fields_and_defaults_language_to_en(
    db_session, instructor
):
    """C2.2: a Course row stores its fields; language defaults to "en" and cover_url starts empty."""
    from app.models import Course

    course = make_course_row(db_session, instructor, title="Intro", slug="intro")

    db_session.expire_all()
    saved = db_session.get(Course, course.id)

    assert saved.title == "Intro"
    assert saved.status == "draft"
    assert saved.language == "en"
    assert saved.cover_url is None
    assert saved.published_at is None


def test_database_rejects_two_courses_with_the_same_slug(db_session, instructor):
    """C2.2: the Course table refuses a second row with the same slug."""
    make_course_row(db_session, instructor, slug="intro-to-python")

    with pytest.raises(IntegrityError):
        make_course_row(db_session, instructor, slug="intro-to-python")


def test_database_rejects_the_same_assistant_twice_on_one_course(
    db_session, instructor, assistant
):
    """C2.3: a CourseStaff row is unique per (course, user) pair."""
    from app.models import CourseStaff

    course = make_course_row(db_session, instructor)
    db_session.add(CourseStaff(course_id=course.id, user_id=assistant.id))
    db_session.commit()

    db_session.add(CourseStaff(course_id=course.id, user_id=assistant.id))
    with pytest.raises(IntegrityError):
        db_session.commit()


# --- C2.3: create a course ---


def test_instructor_creates_a_draft_course(instructor_client):
    """D1 and C2.3: a new course starts as draft and gets a slug from its title."""
    response = post_course(instructor_client, title="Intro to Python")

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "draft"
    assert body["slug"] == "intro-to-python"


def test_new_course_belongs_to_the_instructor_who_created_it(
    instructor_client, instructor, db_session
):
    """C2.3: the course's instructor_id is the logged-in instructor."""
    from app.models import Course

    course = new_course(instructor_client)

    db_session.expire_all()
    saved = db_session.get(Course, course["id"])
    assert saved.instructor_id == instructor.id


def test_admin_can_create_a_course(admin_client):
    """C2.3: an admin may create a course."""
    response = post_course(admin_client)

    assert response.status_code == 201


def test_student_cannot_create_a_course(student_client):
    """C2.3: a student gets 403 when creating a course."""
    response = post_course(student_client)

    assert response.status_code == 403


def test_anonymous_visitor_cannot_create_a_course(client):
    """C2.3: a logged-out visitor gets 401 when creating a course."""
    response = post_course(client)

    assert response.status_code == 401


@pytest.mark.parametrize("title", ["", "   "])
def test_blank_title_is_rejected(instructor_client, title):
    """C2.3: a course needs a title that is not blank."""
    response = post_course(instructor_client, title=title)

    assert response.status_code == 422


def test_two_courses_with_the_same_title_get_different_slugs(instructor_client):
    """C2.2: when a slug is taken, the second course gets a numeric suffix."""
    first = new_course(instructor_client, title="Intro to Python")
    second = new_course(instructor_client, title="Intro to Python")

    assert first["slug"] == "intro-to-python"
    assert second["slug"] == "intro-to-python-2"


# --- C2.3: update a course ---


def test_owner_updates_the_course_title(instructor_client):
    """C2.3: the owner can change the title of their course."""
    course = new_course(instructor_client)

    response = patch_with_csrf(
        instructor_client,
        f"/courses/{course['id']}",
        json={"title": "Python for Teams"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Python for Teams"


def test_owner_updates_every_editable_field(instructor_client, db_session):
    """C2.3: title, short_description, description, category_id and level can all be changed."""
    from app.models import Course

    category = make_category(db_session, "Programming")
    course = new_course(instructor_client)
    changes = {
        "title": "Advanced Python",
        "short_description": "Go further.",
        "description": "Deeper topics.",
        "category_id": category.id,
        "level": "advanced",
    }

    response = patch_with_csrf(
        instructor_client, f"/courses/{course['id']}", json=changes
    )

    assert response.status_code == 200
    db_session.expire_all()
    saved = db_session.get(Course, course["id"])
    for field, value in changes.items():
        assert getattr(saved, field) == value


def test_other_instructor_cannot_update_a_course(
    instructor_client, other_instructor_client
):
    """C2.3: an instructor who does not own the course gets 403."""
    course = new_course(instructor_client)

    response = patch_with_csrf(
        other_instructor_client, f"/courses/{course['id']}", json={"title": "Hijacked"}
    )

    assert response.status_code == 403


def test_assigned_assistant_can_update_the_course(
    instructor_client, assistant, assistant_client
):
    """A1.17d and C2.3: an assistant assigned to the course can edit it."""
    course = new_course(instructor_client)
    assigned = post_staff(instructor_client, course["id"], assistant.id)
    assert assigned.status_code == 201

    response = patch_with_csrf(
        assistant_client, f"/courses/{course['id']}", json={"title": "Assistant edit"}
    )

    assert response.status_code == 200


def test_unassigned_assistant_cannot_update_the_course(
    instructor_client, assistant_client
):
    """A1.17d: an assistant who is not assigned to the course gets 403."""
    course = new_course(instructor_client)

    response = patch_with_csrf(
        assistant_client, f"/courses/{course['id']}", json={"title": "Nope"}
    )

    assert response.status_code == 403


def test_student_cannot_update_a_course(instructor_client, student_client):
    """C2.3: a student gets 403 when editing a course."""
    course = new_course(instructor_client)

    response = patch_with_csrf(
        student_client, f"/courses/{course['id']}", json={"title": "Nope"}
    )

    assert response.status_code == 403


def test_anonymous_visitor_cannot_update_a_course(instructor_client, client):
    """C2.3: a logged-out visitor gets 401 when editing a course."""
    course = new_course(instructor_client)

    response = patch_with_csrf(
        client, f"/courses/{course['id']}", json={"title": "Nope"}
    )

    assert response.status_code == 401


def test_admin_can_update_any_course(instructor_client, admin_client):
    """C2.3: an admin can edit a course owned by someone else."""
    course = new_course(instructor_client)

    response = patch_with_csrf(
        admin_client, f"/courses/{course['id']}", json={"title": "Admin edit"}
    )

    assert response.status_code == 200


# --- C2.3: assigning assistants (CourseStaff) ---


def test_owner_assigns_an_assistant_to_the_course(
    instructor_client, assistant, db_session
):
    """C2.3: the owner assigns an assistant, which creates a CourseStaff row."""
    from app.models import CourseStaff

    course = new_course(instructor_client)

    response = post_staff(instructor_client, course["id"], assistant.id)

    assert response.status_code == 201
    db_session.expire_all()
    row = (
        db_session.query(CourseStaff)
        .filter_by(course_id=course["id"], user_id=assistant.id)
        .first()
    )
    assert row is not None


@pytest.mark.parametrize("role", ["student", "instructor"])
def test_only_assistants_can_be_assigned_to_a_course(
    instructor_client, make_user, role
):
    """C2.3: assigning a user whose role is not assistant gets 422."""
    course = new_course(instructor_client)
    other = make_user(role=role)

    response = post_staff(instructor_client, course["id"], other.id)

    assert response.status_code == 422


def test_assigning_the_same_assistant_twice_is_409(instructor_client, assistant):
    """C2.3: one assistant can be assigned to a course only once."""
    course = new_course(instructor_client)
    first = post_staff(instructor_client, course["id"], assistant.id)
    assert first.status_code == 201

    second = post_staff(instructor_client, course["id"], assistant.id)

    assert second.status_code == 409


def test_assistant_cannot_assign_other_staff(
    instructor_client, assistant_client, assistant, make_user
):
    """C2.3: only the owner or an admin may assign staff, so an assistant gets 403."""
    course = new_course(instructor_client)
    first = post_staff(instructor_client, course["id"], assistant.id)
    assert first.status_code == 201
    another_assistant = make_user(role="assistant")

    response = post_staff(assistant_client, course["id"], another_assistant.id)

    assert response.status_code == 403


def test_other_instructor_cannot_assign_staff(
    instructor_client, other_instructor_client, assistant
):
    """C2.3: an instructor who does not own the course gets 403 when assigning staff."""
    course = new_course(instructor_client)

    response = post_staff(other_instructor_client, course["id"], assistant.id)

    assert response.status_code == 403


def test_admin_can_assign_staff(instructor_client, admin_client, assistant):
    """C2.3: an admin may assign an assistant to any course."""
    course = new_course(instructor_client)

    response = post_staff(admin_client, course["id"], assistant.id)

    assert response.status_code == 201


# --- C2.3: listing my courses ---


def test_my_courses_lists_only_the_instructors_own_courses(
    instructor_client, other_instructor_client
):
    """C2.3: GET /courses/mine shows the caller's courses and not someone else's."""
    mine = new_course(instructor_client, title="Mine")
    theirs = new_course(other_instructor_client, title="Theirs")

    response = instructor_client.get("/courses/mine")

    assert response.status_code == 200
    ids = [course["id"] for course in response.json()]
    assert mine["id"] in ids
    assert theirs["id"] not in ids


def test_my_courses_lists_courses_an_assistant_is_assigned_to(
    instructor_client, assistant_client, assistant
):
    """A1.17d: an assistant sees the courses they are assigned to, and no others."""
    assigned = new_course(instructor_client, title="Assigned")
    unassigned = new_course(instructor_client, title="Unassigned")
    post_staff(instructor_client, assigned["id"], assistant.id)

    response = assistant_client.get("/courses/mine")

    assert response.status_code == 200
    ids = [course["id"] for course in response.json()]
    assert assigned["id"] in ids
    assert unassigned["id"] not in ids


def test_student_cannot_list_my_courses(student_client):
    """C2.3: a student gets 403 on GET /courses/mine."""
    response = student_client.get("/courses/mine")

    assert response.status_code == 403
