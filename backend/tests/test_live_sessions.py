"""Tests for session CRUD, the bulk join link, the session list and session notes (L3.3, L3.12b)."""

from datetime import timedelta

import pytest

from tests.conftest_phase2 import *
from tests.helpers import utc_now
from tests.phase2_helpers import post_staff
from tests.phase3_helpers import (
    ZOOM_JOIN_URL,
    access_flags,
    get_session,
    list_sessions,
    new_grant,
    new_live_course,
    new_session,
    patch_session,
    post_join_link_to_course,
    post_session,
    session_row,
    time_window,
)

NOTES = "Bring a laptop. Read chapter 2 before class."


# --- L3.3: session CRUD ---


def test_owner_creates_a_session(instructor_client):
    """L3.3: the course owner creates a session and gets its JSON back."""
    course = new_live_course(instructor_client)

    session = new_session(instructor_client, course["id"], title="Week 1 live class")

    assert session["title"] == "Week 1 live class"
    assert "id" in session


def test_other_instructor_cannot_create_a_session(
    instructor_client, other_instructor_client
):
    """L3.3: an instructor who does not own the course gets 403."""
    course = new_live_course(instructor_client)

    response = post_session(other_instructor_client, course["id"])

    assert response.status_code == 403, response.text


def test_student_cannot_create_a_session(instructor_client, student_client):
    """L3.3: a student gets 403 when creating a session."""
    course = new_live_course(instructor_client)

    response = post_session(student_client, course["id"])

    assert response.status_code == 403, response.text


def test_unassigned_assistant_cannot_create_a_session(
    instructor_client, assistant_client
):
    """L3.3: an assistant not assigned to the course gets 403."""
    course = new_live_course(instructor_client)

    response = post_session(assistant_client, course["id"])

    assert response.status_code == 403, response.text


def test_assigned_assistant_can_create_a_session(
    instructor_client, assistant_client, assistant
):
    """L3.3: an assistant assigned to the course can create a session."""
    course = new_live_course(instructor_client)
    assert post_staff(instructor_client, course["id"], assistant.id).status_code == 201

    response = post_session(assistant_client, course["id"])

    assert response.status_code == 201, response.text


def test_anonymous_cannot_create_a_session(instructor_client, client):
    """L3.3: an anonymous caller gets 401."""
    course = new_live_course(instructor_client)

    response = post_session(client, course["id"])

    assert response.status_code == 401, response.text


def test_session_that_ends_before_it_starts_is_rejected(instructor_client):
    """L3.3: ends_at earlier than starts_at returns 422."""
    course = new_live_course(instructor_client)
    starts_at, _ = time_window()
    ends_at = (utc_now() + timedelta(hours=12)).isoformat()
    assert ends_at < starts_at

    response = post_session(
        instructor_client, course["id"], starts_at=starts_at, ends_at=ends_at
    )

    assert response.status_code == 422, response.text


@pytest.mark.parametrize("days", [0, 366])
def test_access_days_outside_1_to_365_is_rejected(instructor_client, days):
    """L3.3 / LIVE-5: access_days must be between 1 and 365."""
    course = new_live_course(instructor_client)

    response = post_session(instructor_client, course["id"], access_days=days)

    assert response.status_code == 422, response.text


def test_owner_edits_a_session_title(instructor_client, db_session):
    """L3.3: the course owner can change a session's title."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])

    response = patch_session(instructor_client, session["id"], title="Renamed class")

    assert response.status_code == 200, response.text
    assert session_row(db_session, session["id"]).title == "Renamed class"


def test_student_cannot_edit_a_session(instructor_client, student_client):
    """L3.3: a student gets 403 when editing a session."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])

    response = patch_session(student_client, session["id"], title="Hacked")

    assert response.status_code == 403, response.text


def test_patching_join_link_to_null_clears_it(instructor_client, db_session):
    """L3.3: setting join_url to null removes the join link."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"], join_url=ZOOM_JOIN_URL)

    response = patch_session(instructor_client, session["id"], join_url=None)

    assert response.status_code == 200, response.text
    assert session_row(db_session, session["id"]).join_url is None


def test_bulk_join_link_sets_every_session_in_the_course(instructor_client, db_session):
    """L3.3: one join link applied to a course updates every session of that course."""
    course = new_live_course(instructor_client)
    first = new_session(instructor_client, course["id"], title="Week 1")
    second = new_session(instructor_client, course["id"], title="Week 2")

    response = post_join_link_to_course(instructor_client, course["id"], ZOOM_JOIN_URL)

    assert response.status_code == 200, response.text
    assert response.json() == {"updated": 2}
    assert session_row(db_session, first["id"]).join_url == ZOOM_JOIN_URL
    assert session_row(db_session, second["id"]).join_url == ZOOM_JOIN_URL


def test_bulk_join_link_by_a_student_is_forbidden(instructor_client, student_client):
    """L3.3: a student gets 403 for the bulk join link."""
    course = new_live_course(instructor_client)
    new_session(instructor_client, course["id"])

    response = post_join_link_to_course(student_client, course["id"], ZOOM_JOIN_URL)

    assert response.status_code == 403, response.text


def test_bulk_join_link_rejects_a_non_zoom_url_and_changes_nothing(
    instructor_client, db_session
):
    """L3.3: an invalid bulk link returns 422 and no session is changed."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])

    response = post_join_link_to_course(
        instructor_client, course["id"], "https://example.com/j/1"
    )

    assert response.status_code == 422, response.text
    assert session_row(db_session, session["id"]).join_url is None


def test_session_list_is_ordered_by_start_time(instructor_client):
    """L3.3: the session list is ordered by starts_at, not by creation order."""
    course = new_live_course(instructor_client)
    later_start, later_end = time_window(days=3)
    early_start, early_end = time_window(days=2)
    new_session(
        instructor_client,
        course["id"],
        title="Later",
        starts_at=later_start,
        ends_at=later_end,
    )
    new_session(
        instructor_client,
        course["id"],
        title="Early",
        starts_at=early_start,
        ends_at=early_end,
    )

    response = list_sessions(instructor_client, course["id"])

    assert response.status_code == 200, response.text
    assert [item["title"] for item in response.json()] == ["Early", "Later"]


def test_session_list_shows_titles_times_and_access_flag_to_a_student(
    instructor_client, student_client
):
    """L3.3: a student who can see the course gets titles, times and a has_access flag."""
    course = new_live_course(instructor_client)
    new_session(instructor_client, course["id"], title="Week 1 live class")

    response = list_sessions(student_client, course["id"])

    assert response.status_code == 200, response.text
    item = response.json()[0]
    assert item["title"] == "Week 1 live class"
    assert "starts_at" in item
    assert "ends_at" in item
    assert item["has_access"] is False


def test_session_list_has_access_true_after_a_grant(
    instructor_client, student_client, student
):
    """L3.3: the has_access flag becomes true once the student is granted access."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    new_grant(instructor_client, session["id"], student.id)

    assert access_flags(student_client, course["id"]) == {session["id"]: True}


def test_session_list_is_readable_anonymously_with_no_access(instructor_client, client):
    """L3.3: an anonymous caller who can see the course gets has_access false on every session."""
    course = new_live_course(instructor_client)
    new_session(instructor_client, course["id"])

    response = list_sessions(client, course["id"])

    assert response.status_code == 200, response.text
    assert all(item["has_access"] is False for item in response.json())


# --- L3.12b: session notes ---


def test_notes_saved_by_owner_are_returned_to_a_student_with_access(
    instructor_client, student_client, student
):
    """L3.12b: notes saved by the owner show in the session for a student with access."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    assert (
        patch_session(instructor_client, session["id"], notes=NOTES).status_code == 200
    )
    new_grant(instructor_client, session["id"], student.id)

    response = get_session(student_client, session["id"])

    assert response.status_code == 200, response.text
    assert response.json()["notes"] == NOTES


def test_notes_come_back_as_plain_text_unchanged(instructor_client):
    """L3.12b: notes are plain text; the owner reads back exactly what was saved."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    assert (
        patch_session(instructor_client, session["id"], notes=NOTES).status_code == 200
    )

    response = get_session(instructor_client, session["id"])

    assert response.status_code == 200, response.text
    assert response.json()["notes"] == NOTES


def test_notes_are_hidden_from_a_student_without_access(
    instructor_client, student_client
):
    """L3.12b: a student without access gets no notes (403, or a response with notes absent or null)."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    assert (
        patch_session(instructor_client, session["id"], notes=NOTES).status_code == 200
    )

    response = get_session(student_client, session["id"])

    assert NOTES not in response.text
    if response.status_code == 200:
        assert response.json().get("notes") is None
    else:
        assert response.status_code == 403, response.text


def test_student_cannot_save_notes(instructor_client, student_client):
    """L3.12b: a student gets 403 when saving notes."""
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])

    response = patch_session(student_client, session["id"], notes="Changed by student")

    assert response.status_code == 403, response.text
