"""Tests for sections and lessons: models, CRUD, reordering and content types (C2.4 to C2.7)."""

import pytest

from tests.conftest_phase2 import *
from tests.helpers import post_with_csrf
from tests.phase2_helpers import (
    delete_with_csrf,
    make_course_row,
    new_course,
    new_lesson,
    new_section,
    patch_with_csrf,
    post_lesson,
    post_section,
)

VALID_VIDEO_LINKS = [
    "https://www.youtube.com/watch?v=abc123",
    "https://youtu.be/abc123",
    "https://vimeo.com/123456",
    "https://zoom.us/rec/share/abc123",
]

INVALID_VIDEO_LINKS = [
    "http://www.youtube.com/watch?v=abc123",  # not https
    "https://example.com/video.mp4",  # host not on the list
    "https://youtube.com.example.net/watch?v=abc123",  # look-alike host
    "not a url",
    "",
]


# --- C2.4: the tables ---


def test_section_and_lesson_rows_keep_their_positions(db_session, instructor):
    """C2.4: Section and Lesson rows store a position."""
    from app.models import Lesson, Section

    course = make_course_row(db_session, instructor)
    section = Section(course_id=course.id, title="Week 1", position=1)
    db_session.add(section)
    db_session.commit()
    lesson = Lesson(
        section_id=section.id,
        title="Variables",
        content_type="text",
        body="Hello",
        position=2,
        is_required=True,
    )
    db_session.add(lesson)
    db_session.commit()

    db_session.expire_all()
    assert db_session.get(Section, section.id).position == 1
    assert db_session.get(Lesson, lesson.id).position == 2


def test_lesson_is_required_by_default(db_session, instructor):
    """C2.4: a lesson with no is_required value is required."""
    from app.models import Lesson, Section

    course = make_course_row(db_session, instructor)
    section = Section(course_id=course.id, title="Week 1", position=1)
    db_session.add(section)
    db_session.commit()
    lesson = Lesson(
        section_id=section.id,
        title="Variables",
        content_type="text",
        body="x",
        position=1,
    )
    db_session.add(lesson)
    db_session.commit()

    db_session.expire_all()
    assert db_session.get(Lesson, lesson.id).is_required is True


def test_deleting_a_section_row_also_deletes_its_lessons(db_session, instructor):
    """C2.4: the database removes a section's lessons when the section is deleted."""
    from sqlalchemy import delete

    from app.models import Lesson, Section

    course = make_course_row(db_session, instructor)
    section = Section(course_id=course.id, title="Week 1", position=1)
    db_session.add(section)
    db_session.commit()
    db_session.add(
        Lesson(
            section_id=section.id, title="L1", content_type="text", body="x", position=1
        )
    )
    db_session.commit()

    db_session.execute(delete(Section).where(Section.id == section.id))
    db_session.commit()

    assert db_session.query(Lesson).count() == 0


# --- C2.5: section CRUD ---


def test_instructor_adds_a_section_with_id_title_and_position(instructor_client):
    """C2.5: POST /courses/{id}/sections returns 201 with id, title and position."""
    course = new_course(instructor_client)

    response = post_section(instructor_client, course["id"], title="Week 1")

    assert response.status_code == 201
    body = response.json()
    assert {"id", "title", "position"} <= set(body)
    assert body["title"] == "Week 1"


def test_new_section_goes_after_the_existing_sections(instructor_client):
    """C2.5: a section added later has a higher position than the one before it."""
    course = new_course(instructor_client)
    first = new_section(instructor_client, course["id"], title="Week 1")
    second = new_section(instructor_client, course["id"], title="Week 2")

    assert second["position"] > first["position"]


def test_instructor_renames_a_section(instructor_client, db_session):
    """C2.5: PATCH /sections/{id} changes the section title."""
    from app.models import Section

    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"], title="Week 1")

    response = patch_with_csrf(
        instructor_client, f"/sections/{section['id']}", json={"title": "Week 2"}
    )

    assert response.status_code == 200
    db_session.expire_all()
    assert db_session.get(Section, section["id"]).title == "Week 2"


def test_deleting_a_section_returns_204(instructor_client):
    """C2.5: DELETE /sections/{id} returns 204."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])

    response = delete_with_csrf(instructor_client, f"/sections/{section['id']}")

    assert response.status_code == 204


def test_deleting_a_section_removes_its_lessons(instructor_client, db_session):
    """C2.5: deleting a section also removes the lessons inside it."""
    from app.models import Lesson

    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])
    new_lesson(instructor_client, section["id"], title="Variables")

    delete_with_csrf(instructor_client, f"/sections/{section['id']}")

    db_session.expire_all()
    assert db_session.query(Lesson).filter_by(section_id=section["id"]).count() == 0


def test_student_cannot_add_a_section(instructor_client, student_client):
    """C2.5: a student gets 403 when adding a section."""
    course = new_course(instructor_client)

    response = post_section(student_client, course["id"])

    assert response.status_code == 403


def test_anonymous_visitor_cannot_add_a_section(instructor_client, client):
    """C2.5: a logged-out visitor gets 401 when adding a section."""
    course = new_course(instructor_client)

    response = post_section(client, course["id"])

    assert response.status_code == 401


# --- C2.5: lesson CRUD ---


def test_instructor_renames_a_lesson_and_sets_required_flag(
    instructor_client, db_session
):
    """C2.5: PATCH /lessons/{id} changes the title, body and is_required."""
    from app.models import Lesson

    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])
    lesson = new_lesson(instructor_client, section["id"], title="Variables")

    response = patch_with_csrf(
        instructor_client,
        f"/lessons/{lesson['id']}",
        json={"title": "Variables and types", "body": "New body", "is_required": False},
    )

    assert response.status_code == 200
    db_session.expire_all()
    saved = db_session.get(Lesson, lesson["id"])
    assert saved.title == "Variables and types"
    assert saved.body == "New body"
    assert saved.is_required is False


def test_deleting_a_lesson_returns_204_and_removes_it(instructor_client, db_session):
    """C2.5: DELETE /lessons/{id} returns 204 and the row is gone."""
    from app.models import Lesson

    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])
    lesson = new_lesson(instructor_client, section["id"])

    response = delete_with_csrf(instructor_client, f"/lessons/{lesson['id']}")

    assert response.status_code == 204
    db_session.expire_all()
    assert db_session.get(Lesson, lesson["id"]) is None


# --- C2.6: reordering ---


def test_reorder_sections_sets_positions_in_list_order(instructor_client, db_session):
    """C2.6: POST /courses/{id}/sections/order saves the positions in the order sent."""
    from app.models import Section

    course = new_course(instructor_client)
    first = new_section(instructor_client, course["id"], title="A")
    second = new_section(instructor_client, course["id"], title="B")
    third = new_section(instructor_client, course["id"], title="C")
    new_order = [third["id"], first["id"], second["id"]]

    response = post_with_csrf(
        instructor_client,
        f"/courses/{course['id']}/sections/order",
        json={"section_ids": new_order},
    )

    assert response.status_code == 200
    db_session.expire_all()
    rows = (
        db_session.query(Section)
        .filter_by(course_id=course["id"])
        .order_by(Section.position)
        .all()
    )
    assert [row.id for row in rows] == new_order


def test_reorder_sections_with_a_missing_id_is_422(instructor_client):
    """C2.6: the reorder list must contain every section of the course."""
    course = new_course(instructor_client)
    first = new_section(instructor_client, course["id"], title="A")
    second = new_section(instructor_client, course["id"], title="B")
    new_section(instructor_client, course["id"], title="C")

    response = post_with_csrf(
        instructor_client,
        f"/courses/{course['id']}/sections/order",
        json={"section_ids": [first["id"], second["id"]]},
    )

    assert response.status_code == 422


def test_reorder_sections_with_an_unknown_id_is_422(instructor_client):
    """C2.6: the reorder list must not contain ids that are not sections of the course."""
    course = new_course(instructor_client)
    first = new_section(instructor_client, course["id"], title="A")
    second = new_section(instructor_client, course["id"], title="B")

    response = post_with_csrf(
        instructor_client,
        f"/courses/{course['id']}/sections/order",
        json={"section_ids": [first["id"], second["id"], 999999]},
    )

    assert response.status_code == 422


def test_reorder_lessons_sets_positions_in_list_order(instructor_client, db_session):
    """C2.6: POST /sections/{id}/lessons/order saves the lesson positions in the order sent."""
    from app.models import Lesson

    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])
    one = new_lesson(instructor_client, section["id"], title="1")
    two = new_lesson(instructor_client, section["id"], title="2")
    three = new_lesson(instructor_client, section["id"], title="3")
    new_order = [two["id"], three["id"], one["id"]]

    response = post_with_csrf(
        instructor_client,
        f"/sections/{section['id']}/lessons/order",
        json={"lesson_ids": new_order},
    )

    assert response.status_code == 200
    db_session.expire_all()
    rows = (
        db_session.query(Lesson)
        .filter_by(section_id=section["id"])
        .order_by(Lesson.position)
        .all()
    )
    assert [row.id for row in rows] == new_order


def test_reorder_lessons_with_a_missing_id_is_422(instructor_client):
    """C2.6: the lesson reorder list must contain every lesson of the section."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])
    one = new_lesson(instructor_client, section["id"], title="1")
    new_lesson(instructor_client, section["id"], title="2")

    response = post_with_csrf(
        instructor_client,
        f"/sections/{section['id']}/lessons/order",
        json={"lesson_ids": [one["id"]]},
    )

    assert response.status_code == 422


def test_reorder_lessons_with_a_lesson_from_another_section_is_422(instructor_client):
    """C2.6: a lesson from another section is an extra id, so the reorder is refused."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"], title="A")
    other_section = new_section(instructor_client, course["id"], title="B")
    one = new_lesson(instructor_client, section["id"], title="1")
    stranger = new_lesson(instructor_client, other_section["id"], title="X")

    response = post_with_csrf(
        instructor_client,
        f"/sections/{section['id']}/lessons/order",
        json={"lesson_ids": [one["id"], stranger["id"]]},
    )

    assert response.status_code == 422


# --- C2.7: lesson content types ---


def test_new_lesson_returns_id_position_and_required_flag(instructor_client):
    """C2.7: POST /sections/{id}/lessons returns 201 with id, position and is_required."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])

    response = post_lesson(instructor_client, section["id"], title="Variables")

    assert response.status_code == 201
    body = response.json()
    assert {"id", "position", "is_required"} <= set(body)
    assert body["is_required"] is True


def test_text_lesson_may_have_an_empty_body(instructor_client):
    """C2.7: a text lesson is valid even when its body is empty."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])

    response = post_lesson(
        instructor_client, section["id"], content_type="text", body=""
    )

    assert response.status_code == 201


@pytest.mark.parametrize("url", VALID_VIDEO_LINKS)
def test_video_link_accepts_allowed_hosts(instructor_client, url):
    """C2.7: a video_link lesson needs an https link on YouTube, Vimeo or Zoom."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])

    response = post_lesson(
        instructor_client, section["id"], content_type="video_link", body=url
    )

    assert response.status_code == 201


@pytest.mark.parametrize("url", INVALID_VIDEO_LINKS)
def test_video_link_rejects_other_links(instructor_client, url):
    """C2.7: a video_link lesson with a non-https or non-allowed link is refused with 422."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])

    response = post_lesson(
        instructor_client, section["id"], content_type="video_link", body=url
    )

    assert response.status_code == 422


def test_file_lesson_accepts_a_file_key(instructor_client):
    """C2.7: a file lesson stores a file key as its body."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])

    response = post_lesson(
        instructor_client,
        section["id"],
        content_type="file",
        body="uploads/intro-slides.pdf",
    )

    assert response.status_code == 201


@pytest.mark.parametrize("file_key", ["", "   "])
def test_file_lesson_rejects_an_empty_file_key(instructor_client, file_key):
    """C2.7: a file lesson needs a non-empty file key."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])

    response = post_lesson(
        instructor_client, section["id"], content_type="file", body=file_key
    )

    assert response.status_code == 422


def test_unknown_content_type_is_rejected(instructor_client):
    """C2.7: content_type must be text, video_link or file."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])

    response = post_lesson(
        instructor_client, section["id"], content_type="podcast", body="x"
    )

    assert response.status_code == 422


def test_lesson_content_type_cannot_be_changed(instructor_client):
    """C2.7: PATCH /lessons/{id} refuses a new content_type, so the type stays fixed."""
    course = new_course(instructor_client)
    section = new_section(instructor_client, course["id"])
    lesson = new_lesson(
        instructor_client, section["id"], content_type="text", body="Hi"
    )

    response = patch_with_csrf(
        instructor_client,
        f"/lessons/{lesson['id']}",
        json={
            "title": "Lesson 1",
            "content_type": "video_link",
            "body": "https://youtu.be/abc123",
            "is_required": True,
        },
    )

    assert response.status_code == 422
