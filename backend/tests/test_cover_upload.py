"""Tests for cover image upload (C2.11): type and size checks, and saving the file."""

import pytest

from tests.conftest_phase2 import *
from tests.phase2_helpers import JPEG_BYTES, PNG_BYTES, new_course, upload_cover

TWO_MB = 2 * 1024 * 1024


def test_png_upload_returns_a_media_url(instructor_client):
    """C2.11: a valid PNG upload returns 200 and a cover_url under /media/covers/."""
    course = new_course(instructor_client)

    response = upload_cover(instructor_client, course["id"], data=PNG_BYTES)

    assert response.status_code == 200
    assert response.json()["cover_url"].startswith("/media/covers/")


@pytest.mark.parametrize(
    ("data", "content_type"),
    [(PNG_BYTES, "image/png"), (JPEG_BYTES, "image/jpeg")],
)
def test_uploaded_cover_can_be_fetched_with_the_same_bytes(
    instructor_client, data, content_type
):
    """C2.11: PNG and JPEG covers are saved, and GET on the URL returns the same bytes."""
    course = new_course(instructor_client)
    uploaded = upload_cover(
        instructor_client, course["id"], data=data, content_type=content_type
    )
    assert uploaded.status_code == 200

    fetched = instructor_client.get(uploaded.json()["cover_url"])

    assert fetched.status_code == 200
    assert fetched.headers["content-type"].startswith(content_type)
    assert fetched.content == data


def test_uploaded_cover_url_is_stored_on_the_course(instructor_client, db_session):
    """C2.11: the course row keeps the cover_url that the upload returned."""
    from app.models import Course

    course = new_course(instructor_client)
    uploaded = upload_cover(instructor_client, course["id"], data=PNG_BYTES)
    assert uploaded.status_code == 200

    db_session.expire_all()
    assert (
        db_session.get(Course, course["id"]).cover_url == uploaded.json()["cover_url"]
    )


@pytest.mark.parametrize(
    ("content_type", "data"),
    [
        ("image/gif", b"GIF89a" + b"\x00" * 50),
        ("application/pdf", b"%PDF-1.4 " + b"\x00" * 50),
        ("image/webp", b"RIFF" + b"\x00" * 4 + b"WEBP" + b"\x00" * 50),
    ],
)
def test_wrong_file_type_is_422(instructor_client, content_type, data):
    """C2.11: only PNG and JPEG covers are accepted."""
    course = new_course(instructor_client)

    response = upload_cover(
        instructor_client, course["id"], data=data, content_type=content_type
    )

    assert response.status_code == 422


def test_cover_bigger_than_2mb_is_413(instructor_client):
    """C2.11: a cover of 2 MB plus one byte is refused with 413."""
    course = new_course(instructor_client)
    too_big = PNG_BYTES + b"\x00" * (TWO_MB + 1 - len(PNG_BYTES))

    response = upload_cover(instructor_client, course["id"], data=too_big)

    assert response.status_code == 413


def test_student_cannot_upload_a_cover(instructor_client, student_client):
    """C2.11: a student gets 403 when uploading a cover."""
    course = new_course(instructor_client)

    response = upload_cover(student_client, course["id"], data=PNG_BYTES)

    assert response.status_code == 403


def test_other_instructor_cannot_upload_a_cover(
    instructor_client, other_instructor_client
):
    """A1.17f and C2.11: an instructor cannot change the cover of a course they do not own."""
    course = new_course(instructor_client)

    response = upload_cover(other_instructor_client, course["id"], data=PNG_BYTES)

    assert response.status_code == 403
