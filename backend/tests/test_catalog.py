"""Tests for the public catalog and course detail page (C2.9, C2.10, C1, C2)."""

from tests.conftest_phase2 import *
from tests.phase2_helpers import (
    make_category,
    make_published_course,
    new_course,
    new_lesson,
    new_section,
    publish_course,
    set_course_status,
    upload_cover,
)

SECRET_LESSON_BODY = "SECRET-LESSON-BODY-7731"


def titles_in(response):
    """The titles of the courses in a catalog response, in the order returned."""
    return [item["title"] for item in response.json()]


# --- C2.9: the catalog list ---


def test_catalog_lists_published_courses_with_card_fields(client, instructor_client):
    """C2.9: GET /catalog returns a published course with the fields a course card needs."""
    course = make_published_course(instructor_client, title="Intro to Python")

    response = client.get("/catalog")

    assert response.status_code == 200
    items = response.json()
    assert [item["id"] for item in items] == [course["id"]]
    expected_fields = {
        "id",
        "title",
        "slug",
        "short_description",
        "instructor_name",
        "category",
        "cover_url",
        "level",
    }
    assert expected_fields <= set(items[0])


def test_catalog_never_lists_draft_courses(client, instructor_client):
    """C2.9: a draft course does not appear in the catalog."""
    make_published_course(instructor_client, title="Intro to Python")
    new_course(instructor_client, title="Secret Draft")

    response = client.get("/catalog")

    assert response.status_code == 200
    assert titles_in(response) == ["Intro to Python"]


def test_catalog_hides_archived_courses(client, instructor_client, db_session):
    """C2.9: an archived course is hidden from the catalog."""
    make_published_course(instructor_client, title="Intro to Python")
    archived = make_published_course(instructor_client, title="Old Course")
    set_course_status(db_session, archived["id"], "archived")

    response = client.get("/catalog")

    assert response.status_code == 200
    assert titles_in(response) == ["Intro to Python"]


def test_search_q_matches_the_title(client, instructor_client):
    """C2.9: q matches words in the title."""
    make_published_course(instructor_client, title="Intro to Python")
    make_published_course(instructor_client, title="Watercolor Basics")

    response = client.get("/catalog", params={"q": "python"})

    assert response.status_code == 200
    assert titles_in(response) == ["Intro to Python"]


def test_search_q_matches_the_short_description(client, instructor_client):
    """C2.9: q also matches the short description, not only the title."""
    make_published_course(
        instructor_client, title="Coding Basics", short_description="Start with Python."
    )
    make_published_course(
        instructor_client,
        title="Watercolor Basics",
        short_description="Paint with water.",
    )

    response = client.get("/catalog", params={"q": "python"})

    assert response.status_code == 200
    assert titles_in(response) == ["Coding Basics"]


def test_search_q_ignores_case(client, instructor_client):
    """C2.9: search is case-insensitive."""
    make_published_course(instructor_client, title="Intro to Python")

    response = client.get("/catalog", params={"q": "PYTHON"})

    assert response.status_code == 200
    assert titles_in(response) == ["Intro to Python"]


def test_category_filter_returns_only_that_category(
    client, instructor_client, db_session
):
    """C2.9: category_id keeps only the courses in that category."""
    programming = make_category(db_session, "Programming")
    art = make_category(db_session, "Art")
    make_published_course(
        instructor_client, title="Intro to Python", category_id=programming.id
    )
    make_published_course(
        instructor_client, title="Watercolor Basics", category_id=art.id
    )

    response = client.get("/catalog", params={"category_id": art.id})

    assert response.status_code == 200
    assert titles_in(response) == ["Watercolor Basics"]


def test_catalog_item_shows_the_instructor_name(client, instructor_client, instructor):
    """C2.9: each catalog card shows the instructor's name."""
    make_published_course(instructor_client, title="Intro to Python")

    response = client.get("/catalog")

    assert response.status_code == 200
    assert response.json()[0]["instructor_name"] == instructor.name


# --- C2.10: the course detail page ---


def test_course_detail_shows_section_and_lesson_titles(client, instructor_client):
    """C2.10: the detail page lists section titles and lesson titles."""
    course = make_published_course(instructor_client, title="Intro to Python")

    response = client.get(f"/catalog/{course['slug']}")

    assert response.status_code == 200
    assert "Week 1" in response.text
    assert "Lesson 1" in response.text


def test_course_detail_never_includes_lesson_bodies(client, instructor_client):
    """C2.10: locked content is not sent; the lesson body text is not anywhere in the JSON."""
    course = new_course(instructor_client, title="Intro to Python")
    section = new_section(instructor_client, course["id"])
    new_lesson(
        instructor_client, section["id"], title="Variables", body=SECRET_LESSON_BODY
    )
    upload_cover(instructor_client, course["id"])
    assert publish_course(instructor_client, course["id"]).status_code == 200

    response = client.get(f"/catalog/{course['slug']}")

    assert response.status_code == 200
    assert "Variables" in response.text
    assert SECRET_LESSON_BODY not in response.text


def test_course_detail_shows_the_instructor_name(client, instructor_client, instructor):
    """C2 (AC1): the detail page shows the instructor's name."""
    course = make_published_course(instructor_client, title="Intro to Python")

    response = client.get(f"/catalog/{course['slug']}")

    assert response.status_code == 200
    assert instructor.name in response.text


def test_draft_course_detail_is_404_for_anonymous_visitors(client, instructor_client):
    """C2.10 and D1: a draft course is hidden from logged-out visitors."""
    course = new_course(instructor_client, title="Intro to Python")

    response = client.get(f"/catalog/{course['slug']}")

    assert response.status_code == 404


def test_draft_course_detail_is_404_for_students(student_client, instructor_client):
    """C2.10 and D1: a draft course is hidden from students."""
    course = new_course(instructor_client, title="Intro to Python")

    response = student_client.get(f"/catalog/{course['slug']}")

    assert response.status_code == 404


def test_owner_can_open_their_own_draft_course(instructor_client):
    """D1: the author can open a draft course."""
    course = new_course(instructor_client, title="Intro to Python")

    response = instructor_client.get(f"/catalog/{course['slug']}")

    assert response.status_code == 200


def test_admin_can_open_any_draft_course(instructor_client, admin_client):
    """D1: an admin can open a draft course written by someone else."""
    course = new_course(instructor_client, title="Intro to Python")

    response = admin_client.get(f"/catalog/{course['slug']}")

    assert response.status_code == 200


def test_other_instructor_cannot_open_someone_elses_draft(
    instructor_client, other_instructor_client
):
    """D1: a draft is visible only to its author and admins, so another instructor gets 404."""
    course = new_course(instructor_client, title="Intro to Python")

    response = other_instructor_client.get(f"/catalog/{course['slug']}")

    assert response.status_code == 404
