"""Tests for the admin settings and the admin overview counts (P5.9 settings, P5.10 overview).

Contract these tests assume (tests/phase5_helpers.py lists the helpers):
- GET /admin/settings (admin only, 403 for others, 401 logged out) -> {"recording_access_days": int, "invite_days": int}.
  Defaults 7 and 3 when nothing is saved.
- PUT /admin/settings (admin only, JSON with both keys) -> 200 same shape.
  recording_access_days must be 1 to 365, invite_days 1 to 30. Otherwise 422.
  Values are stored in platform_settings under keys "recording_access_days" and "invite_days".
  A successful save writes audit_log action "settings.updated" with the admin as actor.
  recording_access_days is the default length for new live-session grants (services/live.py).
- GET /admin/overview (admin only) -> {"users", "courses", "published_courses", "active_enrollments"}.
"""

import pytest

from tests.conftest_phase2 import *
from tests.phase2_helpers import logged_in_client
from tests.phase3_helpers import (
    assert_about_days,
    grant_length,
    new_grant,
    new_live_course,
    new_session,
)
from tests.phase5_helpers import (
    L,
    audit_rows,
    build_course,
    delete_enroll,
    draft_course,
    enrolled_learner,
    get_admin_settings,
    get_overview,
    platform_setting,
    put_admin_settings,
)

OVERVIEW_KEYS = {"users", "courses", "published_courses", "active_enrollments"}


# --- settings ---


def test_settings_default_to_7_and_3_days(admin_client):
    """P5.9: with nothing saved, GET /admin/settings gives recording_access_days 7 and invite_days 3."""
    response = get_admin_settings(admin_client)

    assert response.status_code == 200, response.text
    assert response.json() == {"recording_access_days": 7, "invite_days": 3}


@pytest.mark.parametrize("role", ["instructor", "assistant", "student"])
def test_non_admin_cannot_read_settings(make_client, make_user, role):
    """P5.9: other roles get 403 on GET /admin/settings."""
    client = logged_in_client(make_client, make_user(role=role))

    response = get_admin_settings(client)

    assert response.status_code == 403, response.text


def test_anonymous_cannot_read_settings(client):
    """P5.9: a logged-out visitor gets 401 on GET /admin/settings."""
    response = get_admin_settings(client)

    assert response.status_code == 401, response.text


def test_admin_saves_both_settings_and_gets_them_back(admin_client, db_session):
    """P5.9: PUT returns the saved values in the same shape, the next GET shows them, and both rows are stored."""
    response = put_admin_settings(admin_client, 14, 5)

    assert response.status_code == 200, response.text
    assert response.json() == {"recording_access_days": 14, "invite_days": 5}
    assert get_admin_settings(admin_client).json() == {
        "recording_access_days": 14,
        "invite_days": 5,
    }
    assert platform_setting(db_session, "recording_access_days") == "14"
    assert platform_setting(db_session, "invite_days") == "5"


@pytest.mark.parametrize("recording_days, invite_days", [(1, 1), (365, 30)])
def test_settings_accept_the_edges_of_their_ranges(
    admin_client, recording_days, invite_days
):
    """P5.9: recording_access_days 1 and 365, and invite_days 1 and 30, are all accepted."""
    response = put_admin_settings(admin_client, recording_days, invite_days)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "recording_access_days": recording_days,
        "invite_days": invite_days,
    }


@pytest.mark.parametrize(
    "recording_days, invite_days",
    [(0, 3), (366, 3), (7, 0), (7, 31)],
)
def test_settings_outside_their_ranges_are_422(
    admin_client, db_session, recording_days, invite_days
):
    """P5.9: recording days outside 1 to 365, or invite days outside 1 to 30, give 422 and store nothing."""
    response = put_admin_settings(admin_client, recording_days, invite_days)

    assert response.status_code == 422, response.text
    assert platform_setting(db_session, "recording_access_days") is None
    assert platform_setting(db_session, "invite_days") is None


def test_non_admin_cannot_save_settings(instructor_client, db_session):
    """P5.9: an instructor gets 403 on PUT /admin/settings and nothing is stored."""
    response = put_admin_settings(instructor_client, 14, 5)

    assert response.status_code == 403, response.text
    assert platform_setting(db_session, "recording_access_days") is None


def test_saving_settings_writes_one_audit_row(admin_client, admin, db_session):
    """P5.9: a successful save writes one settings.updated audit row with the admin as actor."""
    assert put_admin_settings(admin_client, 10, 4).status_code == 200

    rows = audit_rows(db_session, "settings.updated")
    assert len(rows) == 1
    assert rows[0]["actor_id"] == admin.id


def test_refused_settings_write_no_audit_row(admin_client, db_session):
    """P5.9: a 422 save writes no settings.updated audit row."""
    assert put_admin_settings(admin_client, 0, 3).status_code == 422

    assert audit_rows(db_session, "settings.updated") == []


def test_saved_recording_access_days_is_the_length_of_new_grants(
    admin_client, instructor_client, make_user, db_session
):
    """P5.9: after the admin sets recording_access_days to 14, a new live grant (no session override) lasts about 14 days."""
    assert put_admin_settings(admin_client, 14, 3).status_code == 200
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    student = make_user(role="student")

    new_grant(instructor_client, session["id"], student.id)

    assert_about_days(grant_length(db_session, student.id, session["id"]), 14)


# --- overview ---


def test_overview_counts_for_a_new_site(admin_client, admin):
    """P5.10: a site with only the admin has 1 user, no courses and no enrollments."""
    response = get_overview(admin_client)

    assert response.status_code == 200, response.text
    assert set(response.json()) == OVERVIEW_KEYS
    assert response.json() == {
        "users": 1,
        "courses": 0,
        "published_courses": 0,
        "active_enrollments": 0,
    }


def test_overview_counts_a_new_user(admin_client, make_user):
    """P5.10: a new user raises the users count."""
    make_user(role="student")

    response = get_overview(admin_client)

    assert response.json()["users"] == 2


def test_overview_counts_a_published_course_and_a_draft_separately(
    admin_client, instructor_client
):
    """P5.10: a published course counts in courses and published_courses. A draft counts only in courses."""
    build_course(instructor_client, [[L("text")]], title="Published One")
    draft_course(instructor_client, [L("text")], title="Draft One")

    body = get_overview(admin_client).json()

    assert body["courses"] == 2
    assert body["published_courses"] == 1


def test_overview_counts_active_enrollments(
    admin_client, instructor_client, make_client, make_user
):
    """P5.10: an enrollment raises active_enrollments. A drop lowers it again."""
    course = build_course(instructor_client, [[L("text")]])
    client, _ = enrolled_learner(make_client, make_user, course["course"]["id"])
    assert get_overview(admin_client).json()["active_enrollments"] == 1

    assert delete_enroll(client, course["course"]["id"]).status_code == 204

    assert get_overview(admin_client).json()["active_enrollments"] == 0


@pytest.mark.parametrize("role", ["instructor", "assistant", "student"])
def test_non_admin_cannot_read_the_overview(make_client, make_user, role):
    """P5.10: other roles get 403 on GET /admin/overview."""
    client = logged_in_client(make_client, make_user(role=role))

    response = get_overview(client)

    assert response.status_code == 403, response.text


def test_anonymous_cannot_read_the_overview(client):
    """P5.10: a logged-out visitor gets 401 on GET /admin/overview."""
    response = get_overview(client)

    assert response.status_code == 401, response.text
