"""Helpers for the Phase 2 tests (catalog and course authoring).

They build courses, sections, lessons and covers through the API, so each test reads like a user's steps.
Helpers named new_* check for success and return the JSON.
Helpers named post_*, patch_*, delete_*, upload_* and publish_* return the raw response,
so a test can check a failure status.
App code is imported only inside the functions that need it.
"""

from tests.helpers import csrf_headers, login, post_with_csrf, utc_now

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 120
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 120


def logged_in_client(make_client, user):
    """Return a new client that has logged in as the given user."""
    test_client = make_client()
    response = login(test_client, user.email)
    assert response.status_code == 200, response.text
    return test_client


def post_course(client, **overrides):
    """POST /courses with a valid body. Keyword arguments replace fields."""
    body = {
        "title": "Intro to Python",
        "short_description": "A short course description.",
        "description": "A full course for complete beginners.",
        "level": "beginner",
    }
    body.update(overrides)
    return post_with_csrf(client, "/courses", json=body)


def new_course(client, **overrides):
    """Create a course and return its JSON. The test fails if the create does not return 201."""
    response = post_course(client, **overrides)
    assert response.status_code == 201, response.text
    return response.json()


def post_section(client, course_id, title="Week 1"):
    """POST a section to a course and return the raw response."""
    return post_with_csrf(
        client, f"/courses/{course_id}/sections", json={"title": title}
    )


def new_section(client, course_id, title="Week 1"):
    """Add a section and return its JSON."""
    response = post_section(client, course_id, title)
    assert response.status_code == 201, response.text
    return response.json()


def post_lesson(
    client, section_id, title="Lesson 1", content_type="text", body="Lesson body"
):
    """POST a lesson to a section and return the raw response."""
    return post_with_csrf(
        client,
        f"/sections/{section_id}/lessons",
        json={"title": title, "content_type": content_type, "body": body},
    )


def new_lesson(client, section_id, **overrides):
    """Add a lesson and return its JSON."""
    response = post_lesson(client, section_id, **overrides)
    assert response.status_code == 201, response.text
    return response.json()


def post_staff(client, course_id, user_id):
    """Assign an assistant to a course. Returns the raw response."""
    return post_with_csrf(
        client, f"/courses/{course_id}/staff", json={"user_id": user_id}
    )


def patch_with_csrf(client, url, json):
    """PATCH with a valid CSRF header. Returns the raw response."""
    return client.patch(url, json=json, headers=csrf_headers(client))


def delete_with_csrf(client, url):
    """DELETE with a valid CSRF header. Returns the raw response."""
    return client.delete(url, headers=csrf_headers(client))


def upload_cover(
    client,
    course_id,
    data=PNG_BYTES,
    content_type="image/png",
    filename="cover.png",
):
    """Upload a cover image as multipart form field "file". Returns the raw response."""
    return client.post(
        f"/courses/{course_id}/cover",
        files={"file": (filename, data, content_type)},
        headers=csrf_headers(client),
    )


def publish_course(client, course_id):
    """POST /courses/{id}/publish. Returns the raw response."""
    return post_with_csrf(client, f"/courses/{course_id}/publish")


def make_ready_course(client, **overrides):
    """A course with one section, one lesson and a cover image, ready to publish. Returns the course JSON."""
    course = new_course(client, **overrides)
    section = new_section(client, course["id"])
    new_lesson(client, section["id"])
    response = upload_cover(client, course["id"])
    assert response.status_code == 200, response.text
    return course


def make_published_course(client, **overrides):
    """A ready course that has been published. Returns the course JSON from create."""
    course = make_ready_course(client, **overrides)
    response = publish_course(client, course["id"])
    assert response.status_code == 200, response.text
    return course


def make_category(db_session, name="Programming"):
    """Insert a Category row directly and return it."""
    from app.models import Category

    category = Category(
        name=name,
        slug=name.lower().replace(" ", "-"),
        created_at=utc_now(),
    )
    db_session.add(category)
    db_session.commit()
    return category


def make_course_row(
    db_session,
    instructor,
    title="Intro to Python",
    slug="intro-to-python",
    status="draft",
):
    """Insert a Course row directly (no API) and return it."""
    from app.models import Course

    course = Course(
        title=title,
        slug=slug,
        short_description="A short course description.",
        description="A full course.",
        instructor_id=instructor.id,
        status=status,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    db_session.add(course)
    db_session.commit()
    return course


def set_course_status(db_session, course_id, status):
    """Change a course's status straight in the database (used for archived courses)."""
    from app.models import Course

    course = db_session.get(Course, course_id)
    course.status = status
    db_session.commit()
