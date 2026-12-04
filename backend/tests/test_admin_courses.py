"""Phase 5b: GET /admin/courses lists every course for the admin courses screen."""

from tests.conftest_phase2 import *
from tests.phase2_helpers import (
    make_category,
    make_published_course,
    new_course,
    patch_with_csrf,
    set_course_status,
)

ITEM_KEYS = {
    "id",
    "title",
    "slug",
    "status",
    "category_id",
    "access_days",
    "instructor_name",
}


def _get_admin_courses(client):
    response = client.get("/admin/courses")
    assert response.status_code == 200, response.text
    return response.json()["items"]


def test_admin_lists_every_course_including_drafts_ordered_by_title(
    admin_client, instructor_client, other_instructor_client, db_session
):
    """Admin courses: every course is listed (drafts, published and archived) in title order."""
    new_course(instructor_client, title="Zebra Basics")
    make_published_course(other_instructor_client, title="Alpha Intro")
    archived = new_course(other_instructor_client, title="Middle Course")
    set_course_status(db_session, archived["id"], "archived")

    items = _get_admin_courses(admin_client)

    assert [item["title"] for item in items] == [
        "Alpha Intro",
        "Middle Course",
        "Zebra Basics",
    ]
    statuses = {item["title"]: item["status"] for item in items}
    assert statuses == {
        "Alpha Intro": "published",
        "Middle Course": "archived",
        "Zebra Basics": "draft",
    }


def test_each_admin_course_row_has_the_listed_fields(
    admin_client, instructor_client, instructor, db_session
):
    """Admin courses: each row has id, title, slug, status, category_id, access_days and instructor_name."""
    category = make_category(db_session, "Programming")
    course = new_course(
        instructor_client, title="Intro to Python", category_id=category.id
    )

    items = _get_admin_courses(admin_client)

    assert len(items) == 1
    item = items[0]
    assert set(item) == ITEM_KEYS
    assert item["id"] == course["id"]
    assert item["slug"] == course["slug"]
    assert item["status"] == "draft"
    assert item["category_id"] == category.id
    assert item["access_days"] is None
    assert item["instructor_name"] == instructor.name


def test_admin_courses_show_each_instructor_name(
    admin_client,
    instructor_client,
    other_instructor_client,
    instructor,
    other_instructor,
):
    """Admin courses: instructor_name is the name of the course's owner, not of the viewer."""
    new_course(instructor_client, title="Owned By Ada")
    new_course(other_instructor_client, title="Owned By Grace")

    by_title = {item["title"]: item for item in _get_admin_courses(admin_client)}

    assert by_title["Owned By Ada"]["instructor_name"] == instructor.name
    assert by_title["Owned By Grace"]["instructor_name"] == other_instructor.name


def test_admin_courses_show_recording_days_once_set(admin_client, instructor_client):
    """Admin courses: access_days shows the course's recording days after an admin sets them."""
    course = new_course(instructor_client, title="Recorded Course")
    response = patch_with_csrf(
        admin_client, f"/courses/{course['id']}", {"access_days": 21}
    )
    assert response.status_code == 200, response.text

    items = _get_admin_courses(admin_client)

    assert items[0]["access_days"] == 21


def test_instructor_cannot_list_admin_courses(instructor_client):
    """Admin courses: an instructor gets 403."""
    response = instructor_client.get("/admin/courses")

    assert response.status_code == 403, response.text


def test_assistant_cannot_list_admin_courses(assistant_client):
    """Admin courses: an assistant gets 403."""
    response = assistant_client.get("/admin/courses")

    assert response.status_code == 403, response.text


def test_student_cannot_list_admin_courses(student_client):
    """Admin courses: a student gets 403."""
    response = student_client.get("/admin/courses")

    assert response.status_code == 403, response.text


def test_anonymous_visitor_cannot_list_admin_courses(client):
    """Admin courses: a logged-out visitor gets 401."""
    response = client.get("/admin/courses")

    assert response.status_code == 401, response.text
