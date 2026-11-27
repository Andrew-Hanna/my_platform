"""Tests for Zoom links, the session table, the join endpoint and link privacy.

Covers L3.1 (Zoom link validation), L3.2 (session fields), L3.11 (join endpoint and
links kept from students) and the Security rule for join and recording links.
"""

import pytest
from sqlalchemy import text

from tests.conftest_phase2 import *
from tests.phase2_helpers import post_staff
from tests.phase3_helpers import (
    ZOOM_JOIN_URL,
    ZOOM_RECORDING_URL,
    expire_grant,
    get_join,
    get_session,
    list_sessions,
    new_grant,
    new_live_course,
    new_session,
    patch_session,
    post_session,
    session_row,
)

ACCEPTED_ZOOM_URLS = [
    "https://zoom.us/j/123456789",
    "https://us02web.zoom.us/j/123456789",
]

REJECTED_URLS = [
    "http://zoom.us/j/123456789",
    "https://example.com/j/123456789",
    "https://zoom.us.evil.com/j/123456789",
    "https://evilzoom.us/j/123456789",
]


# --- L3.1: Zoom link validation ---


@pytest.mark.parametrize("url", ACCEPTED_ZOOM_URLS)
def test_https_zoom_join_link_is_accepted(instructor_client, url):
    """L3.1: an https link on zoom.us or one of its subdomains is accepted for a session's join link."""
    course = new_live_course(instructor_client)

    response = post_session(instructor_client, course["id"], join_url=url)

    assert response.status_code == 201, response.text


@pytest.mark.parametrize("url", REJECTED_URLS)
def test_non_zoom_join_link_is_rejected(instructor_client, url):
    """L3.1: http, other hosts and lookalike hosts are refused for the join link."""
    course = new_live_course(instructor_client)

    response = post_session(instructor_client, course["id"], join_url=url)

    assert response.status_code == 422, response.text
    assert "Join links must be https Zoom links" in response.text


@pytest.mark.parametrize("url", REJECTED_URLS)
def test_non_zoom_recording_link_is_rejected(instructor_client, url):
    """L3.1: the same Zoom rule applies to the recording link."""
    course = new_live_course(instructor_client)

    response = post_session(instructor_client, course["id"], recording_url=url)

    assert response.status_code == 422, response.text


def test_patch_rejects_lookalike_join_link(instructor_client):
    """L3.1: editing a session to a lookalike join link returns 422."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"], join_url=ZOOM_JOIN_URL)

    response = patch_session(
        instructor_client, session["id"], join_url="https://zoom.us.evil.com/j/1"
    )

    assert response.status_code == 422, response.text


def test_patch_rejects_http_recording_link(instructor_client):
    """L3.1: editing a session to an http recording link returns 422."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])

    response = patch_session(
        instructor_client, session["id"], recording_url="http://zoom.us/rec/1"
    )

    assert response.status_code == 422, response.text


# --- L3.2: the session table ---


def test_session_row_stores_join_and_recording_links(instructor_client, db_session):
    """L3.2: a session created through the API stores join_url and recording_url on its row."""
    course = new_live_course(instructor_client)

    session = new_session(
        instructor_client,
        course["id"],
        join_url=ZOOM_JOIN_URL,
        recording_url=ZOOM_RECORDING_URL,
    )

    row = session_row(db_session, session["id"])
    assert row.course_id == course["id"]
    assert row.join_url == ZOOM_JOIN_URL
    assert row.recording_url == ZOOM_RECORDING_URL


def test_session_row_defaults_notes_to_empty_and_price_to_null(
    instructor_client, db_session
):
    """L3.2: notes default to empty text; price and access_days start as null."""
    course = new_live_course(instructor_client)

    session = new_session(instructor_client, course["id"])

    row = session_row(db_session, session["id"])
    assert row.notes == ""
    assert row.price is None
    assert row.access_days is None
    assert row.recording_url is None
    assert row.created_at is not None


def test_live_session_table_has_the_phase3_columns(db_session):
    """L3.2: the live_sessions table has every column in the Phase 3 contract."""
    from app.models import LiveSession

    expected = {
        "id",
        "course_id",
        "title",
        "starts_at",
        "ends_at",
        "join_url",
        "recording_url",
        "notes",
        "access_days",
        "price",
        "created_at",
    }

    assert LiveSession.__tablename__ == "live_sessions"
    assert expected <= set(LiveSession.__table__.columns.keys())


def test_deleting_a_course_deletes_its_sessions(instructor_client, db_session):
    """L3.2: sessions are removed when their course is removed (cascade)."""
    course = new_live_course(instructor_client)
    new_session(instructor_client, course["id"])

    db_session.execute(text("DELETE FROM courses WHERE id = :id"), {"id": course["id"]})
    db_session.commit()

    remaining = db_session.execute(
        text("SELECT count(*) FROM live_sessions WHERE course_id = :id"),
        {"id": course["id"]},
    ).scalar()
    assert remaining == 0


# --- L3.11: the join endpoint ---


def test_student_with_access_gets_the_join_link(
    instructor_client, student_client, student
):
    """L3.11: a student with a valid grant gets the join URL from GET /sessions/{id}/join."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"], join_url=ZOOM_JOIN_URL)
    new_grant(instructor_client, session["id"], student.id)

    response = get_join(student_client, session["id"])

    assert response.status_code == 200, response.text
    assert response.json() == {"url": ZOOM_JOIN_URL}


def test_student_without_access_is_refused_the_join_link(
    instructor_client, student_client
):
    """L3.11: a student with no grant gets 403 and no link."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"], join_url=ZOOM_JOIN_URL)

    response = get_join(student_client, session["id"])

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "You do not have access to this session"
    assert ZOOM_JOIN_URL not in response.text


def test_student_with_expired_grant_is_refused_the_join_link(
    instructor_client, student_client, student, db_session
):
    """L3.11: an expired grant gives no join link."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"], join_url=ZOOM_JOIN_URL)
    new_grant(instructor_client, session["id"], student.id)
    expire_grant(db_session, student.id, session["id"])

    response = get_join(student_client, session["id"])

    assert response.status_code == 403, response.text


def test_instructor_gets_join_link_without_a_grant(instructor_client):
    """L3.11: the course owner can open the join link without a grant."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"], join_url=ZOOM_JOIN_URL)

    response = get_join(instructor_client, session["id"])

    assert response.status_code == 200, response.text
    assert response.json() == {"url": ZOOM_JOIN_URL}


def test_assigned_assistant_gets_join_link_without_a_grant(
    instructor_client, assistant_client, assistant
):
    """L3.11: an assistant assigned to the course can open the join link without a grant."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"], join_url=ZOOM_JOIN_URL)
    assert post_staff(instructor_client, course["id"], assistant.id).status_code == 201

    response = get_join(assistant_client, session["id"])

    assert response.status_code == 200, response.text
    assert response.json() == {"url": ZOOM_JOIN_URL}


def test_admin_gets_join_link_without_a_grant(instructor_client, admin_client):
    """L3.11: an admin can open the join link without a grant."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"], join_url=ZOOM_JOIN_URL)

    response = get_join(admin_client, session["id"])

    assert response.status_code == 200, response.text
    assert response.json() == {"url": ZOOM_JOIN_URL}


def test_join_endpoint_returns_404_when_no_link_is_set(instructor_client):
    """L3.11: a session with no join link returns 404 "No join link set yet"."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])

    response = get_join(instructor_client, session["id"])

    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "No join link set yet"


def test_join_endpoint_requires_login(instructor_client, client):
    """L3.11: an anonymous caller gets 401 from the join endpoint."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"], join_url=ZOOM_JOIN_URL)

    response = get_join(client, session["id"])

    assert response.status_code == 401, response.text


# --- L3.11 and Security: links are kept out of student-facing responses ---


def test_session_list_never_shows_links_to_a_student_with_access(
    instructor_client, student_client, student
):
    """L3.11 / Security: the session list has no join_url or recording_url, even for a student with access."""
    course = new_live_course(instructor_client)
    session = new_session(
        instructor_client,
        course["id"],
        join_url=ZOOM_JOIN_URL,
        recording_url=ZOOM_RECORDING_URL,
    )
    new_grant(instructor_client, session["id"], student.id)

    response = list_sessions(student_client, course["id"])

    assert response.status_code == 200, response.text
    item = response.json()[0]
    assert "join_url" not in item
    assert "recording_url" not in item
    assert ZOOM_JOIN_URL not in response.text
    assert ZOOM_RECORDING_URL not in response.text


def test_session_detail_never_shows_links_to_a_student_with_access(
    instructor_client, student_client, student
):
    """Security: a student with access cannot copy the Zoom or recording link from GET /sessions/{id}."""
    course = new_live_course(instructor_client)
    session = new_session(
        instructor_client,
        course["id"],
        join_url=ZOOM_JOIN_URL,
        recording_url=ZOOM_RECORDING_URL,
    )
    new_grant(instructor_client, session["id"], student.id)

    response = get_session(student_client, session["id"])

    assert response.status_code == 200, response.text
    assert "join_url" not in response.json()
    assert "recording_url" not in response.json()
    assert ZOOM_JOIN_URL not in response.text
    assert ZOOM_RECORDING_URL not in response.text


def test_session_detail_is_refused_to_a_student_without_access(
    instructor_client, student_client
):
    """Security: a student without access gets 403 from GET /sessions/{id} and no links."""
    course = new_live_course(instructor_client)
    session = new_session(
        instructor_client,
        course["id"],
        join_url=ZOOM_JOIN_URL,
        recording_url=ZOOM_RECORDING_URL,
    )

    response = get_session(student_client, session["id"])

    assert response.status_code == 403, response.text
    assert ZOOM_JOIN_URL not in response.text
    assert ZOOM_RECORDING_URL not in response.text


def test_session_detail_shows_both_links_to_the_instructor(instructor_client):
    """Security: managers see the join and recording links in GET /sessions/{id}."""
    course = new_live_course(instructor_client)
    session = new_session(
        instructor_client,
        course["id"],
        join_url=ZOOM_JOIN_URL,
        recording_url=ZOOM_RECORDING_URL,
    )

    response = get_session(instructor_client, session["id"])

    assert response.status_code == 200, response.text
    assert response.json()["join_url"] == ZOOM_JOIN_URL
    assert response.json()["recording_url"] == ZOOM_RECORDING_URL
