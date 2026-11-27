"""Object-level permission tests: assistants act only on assigned courses (A1.17d),
and a teacher cannot edit another teacher's course, its sections or its lessons (A1.17f)."""

from tests.conftest_phase2 import *
from tests.phase2_helpers import (
    delete_with_csrf,
    new_course,
    new_lesson,
    new_section,
    patch_with_csrf,
    post_section,
    post_staff,
)

# --- A1.17d: assistants ---


def test_assistant_can_edit_the_course_they_are_assigned_to(
    instructor_client, assistant, assistant_client
):
    """A1.17d: an assistant assigned to course A can edit course A."""
    course_a = new_course(instructor_client, title="Course A")
    assert (
        post_staff(instructor_client, course_a["id"], assistant.id).status_code == 201
    )

    response = patch_with_csrf(
        assistant_client,
        f"/courses/{course_a['id']}",
        json={"title": "Course A edited"},
    )

    assert response.status_code == 200


def test_assistant_gets_403_on_a_course_they_are_not_assigned_to(
    instructor_client, other_instructor_client, assistant, assistant_client
):
    """A1.17d: an assistant assigned to course A gets 403 on course B."""
    course_a = new_course(instructor_client, title="Course A")
    course_b = new_course(other_instructor_client, title="Course B")
    assert (
        post_staff(instructor_client, course_a["id"], assistant.id).status_code == 201
    )

    response = patch_with_csrf(
        assistant_client,
        f"/courses/{course_b['id']}",
        json={"title": "Course B edited"},
    )

    assert response.status_code == 403


def test_assistant_can_add_a_section_to_the_course_they_are_assigned_to(
    instructor_client, assistant, assistant_client
):
    """A1.17d: an assigned assistant can add a section to the course."""
    course = new_course(instructor_client)
    assert post_staff(instructor_client, course["id"], assistant.id).status_code == 201

    response = post_section(assistant_client, course["id"], title="Week 1")

    assert response.status_code == 201


def test_assistant_cannot_edit_a_section_of_an_unassigned_course(
    other_instructor_client, assistant_client
):
    """A1.17d: an unassigned assistant gets 403 on a section of someone else's course."""
    course_b = new_course(other_instructor_client, title="Course B")
    section_b = new_section(other_instructor_client, course_b["id"], title="Week 1")

    response = patch_with_csrf(
        assistant_client, f"/sections/{section_b['id']}", json={"title": "Hijacked"}
    )

    assert response.status_code == 403


# --- A1.17f: a teacher cannot change another teacher's course ---


def test_teacher_gets_403_editing_another_teachers_course(
    instructor_client, other_instructor_client
):
    """A1.17f: teacher A gets 403 editing course B, which teacher B owns."""
    course_b = new_course(other_instructor_client, title="Course B")

    response = patch_with_csrf(
        instructor_client, f"/courses/{course_b['id']}", json={"title": "Hijacked"}
    )

    assert response.status_code == 403


def test_teacher_gets_403_editing_a_section_of_another_teachers_course(
    instructor_client, other_instructor_client
):
    """A1.17f: teacher A gets 403 on a section endpoint for course B."""
    course_b = new_course(other_instructor_client, title="Course B")
    section_b = new_section(other_instructor_client, course_b["id"], title="Week 1")

    response = patch_with_csrf(
        instructor_client, f"/sections/{section_b['id']}", json={"title": "Hijacked"}
    )

    assert response.status_code == 403


def test_teacher_gets_403_editing_a_lesson_of_another_teachers_course(
    instructor_client, other_instructor_client
):
    """A1.17f: teacher A gets 403 on a lesson endpoint for course B."""
    course_b = new_course(other_instructor_client, title="Course B")
    section_b = new_section(other_instructor_client, course_b["id"], title="Week 1")
    lesson_b = new_lesson(other_instructor_client, section_b["id"], title="Lesson 1")

    response = patch_with_csrf(
        instructor_client, f"/lessons/{lesson_b['id']}", json={"title": "Hijacked"}
    )

    assert response.status_code == 403


def test_teacher_gets_403_adding_a_section_to_another_teachers_course(
    instructor_client, other_instructor_client
):
    """A1.17f: teacher A gets 403 when adding a section to course B."""
    course_b = new_course(other_instructor_client, title="Course B")

    response = post_section(instructor_client, course_b["id"], title="Sneaky")

    assert response.status_code == 403


def test_teacher_gets_403_deleting_a_section_of_another_teachers_course(
    instructor_client, other_instructor_client
):
    """A1.17f: teacher A gets 403 when deleting a section of course B."""
    course_b = new_course(other_instructor_client, title="Course B")
    section_b = new_section(other_instructor_client, course_b["id"], title="Week 1")

    response = delete_with_csrf(instructor_client, f"/sections/{section_b['id']}")

    assert response.status_code == 403
