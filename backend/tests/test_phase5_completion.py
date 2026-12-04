"""Tests for the Phase 5 gaps: audit log screen API, per-session recording days, report date range, CSV encoding.

Contract these tests assume:
- GET /admin/audit-log?page=&page_size= -> {"items", "total", "page", "page_size"}.
  Each item: {"id", "actor_name", "action", "target_type", "target_id", "meta", "created_at"}, newest first.
  Admin only: 403 for other roles, 401 when logged out.
- GET /courses/{id}/reports/summary and /reports/progress.csv accept optional from=YYYY-MM-DD and to=YYYY-MM-DD.
  The range is inclusive and matches the enrollment date (UTC). With no range, all enrollments count.
  from later than to -> 422 "Start date must be on or before end date".
  The summary also returns "by_day": [{"date", "enrolled"}], only for days with at least one enrollment in range.
- The progress CSV starts with a UTF-8 byte order mark so Excel reads non-ASCII names correctly.
- PATCH /sessions/{id} with access_days sets it; null clears it; 0 or 366 -> 422; students 403.
"""

import pytest
from sqlalchemy import text

from tests.conftest_phase2 import *
from tests.phase2_helpers import csrf_headers, logged_in_client, patch_with_csrf
from tests.phase3_helpers import new_live_course, new_session
from tests.phase5_helpers import (
    L,
    build_course,
    enrolled_learner,
    get_progress_csv,
    get_summary,
    put_admin_settings,
)


def _audit(client, **params):
    return client.get("/admin/audit-log", params=params)


def _backdate_enrollment(db_session, user_id, course_id, day):
    db_session.execute(
        text(
            "UPDATE enrollments SET enrolled_at = :day WHERE user_id = :user_id AND course_id = :course_id"
        ),
        {"day": f"{day} 12:00:00+00", "user_id": user_id, "course_id": course_id},
    )
    db_session.commit()


def _sessions_patch(client, session_id, body):
    return patch_with_csrf(client, f"/sessions/{session_id}", json=body)


# --- audit log ---


def test_audit_log_lists_role_changes_newest_first(admin_client, make_user, db_session):
    target = make_user(role="student", name="Mia")
    admin_client.patch(
        f"/admin/users/{target.id}/role",
        json={"role": "instructor"},
        headers=csrf_headers(admin_client),
    )
    put_admin_settings(admin_client, 14, 5)

    body = _audit(admin_client).json()

    assert body["total"] >= 2
    assert body["page"] == 1
    actions = [item["action"] for item in body["items"]]
    assert actions[0] == "settings.updated"
    assert "user.role_changed" in actions


def test_audit_log_item_shape_and_actor_name(admin_client, make_user):
    target = make_user(role="student", name="Mia")
    admin_client.patch(
        f"/admin/users/{target.id}/role",
        json={"role": "assistant"},
        headers=csrf_headers(admin_client),
    )

    item = _audit(admin_client).json()["items"][0]

    assert set(item) == {
        "id",
        "actor_name",
        "action",
        "target_type",
        "target_id",
        "meta",
        "created_at",
    }
    assert item["action"] == "user.role_changed"
    assert item["target_type"] == "user"
    assert item["target_id"] == str(target.id)
    assert item["meta"] == {"from": "student", "to": "assistant"}
    assert item["actor_name"] == "Site Admin"


def test_audit_log_paginates(admin_client):
    put_admin_settings(admin_client, 14, 5)
    put_admin_settings(admin_client, 15, 6)
    put_admin_settings(admin_client, 16, 7)

    first = _audit(admin_client, page=1, page_size=2).json()
    second = _audit(admin_client, page=2, page_size=2).json()

    assert first["page_size"] == 2
    assert len(first["items"]) == 2
    assert second["page"] == 2
    assert first["items"][0]["id"] != second["items"][0]["id"]
    assert first["total"] == second["total"]


@pytest.mark.parametrize("role", ["student", "assistant", "instructor"])
def test_non_admin_cannot_read_the_audit_log(make_client, make_user, role):
    client = logged_in_client(make_client, make_user(role=role))

    assert _audit(client).status_code == 403


def test_anonymous_audit_log_is_401(client):
    assert _audit(client).status_code == 401


def test_audit_log_page_size_is_capped_at_100(admin_client):
    assert _audit(admin_client, page_size=101).status_code == 422


# --- report date range ---


def test_summary_range_counts_only_enrollments_in_the_range(
    instructor_client, make_client, make_user, db_session
):
    course = build_course(instructor_client, [[L("text")]])
    _, old_user = enrolled_learner(
        make_client, make_user, course["course"]["id"], name="Old Learner"
    )
    _backdate_enrollment(db_session, old_user.id, course["course"]["id"], "2024-03-10")
    enrolled_learner(make_client, make_user, course["course"]["id"], name="New Learner")

    response = instructor_client.get(
        f"/courses/{course['course']['id']}/reports/summary",
        params={"from": "2024-03-01", "to": "2024-03-31"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["active_enrollments"] == 1
    assert response.json()["by_day"] == [{"date": "2024-03-10", "enrolled": 1}]


def test_summary_range_is_inclusive_of_both_ends(
    instructor_client, make_client, make_user, db_session
):
    course = build_course(instructor_client, [[L("text")]])
    _, user = enrolled_learner(make_client, make_user, course["course"]["id"])
    _backdate_enrollment(db_session, user.id, course["course"]["id"], "2024-03-31")

    body = instructor_client.get(
        f"/courses/{course['course']['id']}/reports/summary",
        params={"from": "2024-03-31", "to": "2024-03-31"},
    ).json()

    assert body["active_enrollments"] == 1


def test_summary_without_a_range_counts_everything(
    instructor_client, make_client, make_user
):
    course = build_course(instructor_client, [[L("text")]])
    enrolled_learner(make_client, make_user, course["course"]["id"])

    body = get_summary(instructor_client, course["course"]["id"]).json()

    assert body["active_enrollments"] == 1
    assert sum(day["enrolled"] for day in body["by_day"]) == 1


def test_summary_rejects_a_start_after_the_end(instructor_client):
    course = build_course(instructor_client, [[L("text")]])

    response = instructor_client.get(
        f"/courses/{course['course']['id']}/reports/summary",
        params={"from": "2024-04-01", "to": "2024-03-01"},
    )

    assert response.status_code == 422
    assert "Start date must be on or before end date" in response.text


def test_summary_rejects_a_malformed_date(instructor_client):
    course = build_course(instructor_client, [[L("text")]])

    response = instructor_client.get(
        f"/courses/{course['course']['id']}/reports/summary", params={"from": "March"}
    )

    assert response.status_code == 422


def test_csv_respects_the_date_range(
    instructor_client, make_client, make_user, db_session
):
    course = build_course(instructor_client, [[L("text")]])
    _, old_user = enrolled_learner(
        make_client, make_user, course["course"]["id"], name="Old Learner"
    )
    enrolled_learner(make_client, make_user, course["course"]["id"], name="New Learner")
    _backdate_enrollment(db_session, old_user.id, course["course"]["id"], "2024-03-10")

    response = instructor_client.get(
        f"/courses/{course['course']['id']}/reports/progress.csv",
        params={"from": "2024-03-01", "to": "2024-03-31"},
    )

    assert response.status_code == 200, response.text
    text_body = response.text.lstrip("﻿")
    assert "Old Learner" in text_body
    assert "New Learner" not in text_body


# --- CSV encoding ---


def test_progress_csv_starts_with_a_utf8_byte_order_mark(instructor_client):
    course = build_course(instructor_client, [[L("text")]])

    response = get_progress_csv(instructor_client, course["course"]["id"])

    assert response.content.startswith(b"\xef\xbb\xbf")
    assert response.text.lstrip("﻿").startswith("learner_name,email,status")


def test_progress_csv_keeps_non_ascii_names_intact(
    instructor_client, make_client, make_user
):
    course = build_course(instructor_client, [[L("text")]])
    enrolled_learner(make_client, make_user, course["course"]["id"], name="Zoë Ødegård")

    response = get_progress_csv(instructor_client, course["course"]["id"])

    assert "Zoë Ødegård" in response.content.decode("utf-8-sig")


# --- per-session recording days ---


def test_instructor_sets_recording_days_on_a_session(instructor_client):
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])

    response = _sessions_patch(instructor_client, session["id"], {"access_days": 14})

    assert response.status_code == 200, response.text
    assert response.json()["access_days"] == 14


def test_clearing_session_recording_days_falls_back_to_course(instructor_client):
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"], access_days=10)

    response = _sessions_patch(instructor_client, session["id"], {"access_days": None})

    assert response.status_code == 200, response.text
    assert response.json()["access_days"] is None


@pytest.mark.parametrize("value", [0, 366])
def test_session_recording_days_out_of_range_is_422(instructor_client, value):
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])

    response = _sessions_patch(instructor_client, session["id"], {"access_days": value})

    assert response.status_code == 422


def test_student_cannot_set_session_recording_days(
    instructor_client, make_client, make_user
):
    course = new_live_course(instructor_client)
    session = new_session(instructor_client, course["id"])
    student = logged_in_client(make_client, make_user(role="student"))

    response = _sessions_patch(student, session["id"], {"access_days": 5})

    assert response.status_code == 403
