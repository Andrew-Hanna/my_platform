"""Tests for instructor reports: the completion summary and the progress CSV (P5.11).

Contract these tests assume (tests/phase5_helpers.py lists the helpers):
- GET /courses/{id}/reports/summary -> {"active_enrollments", "completed_enrollments", "completion_rate_percent"}.
  completion_rate_percent = completed / active * 100, rounded to one decimal; 0.0 with no active enrollments.
  A learner counts as completed when every required lesson is done. Only active enrollments are counted.
- GET /courses/{id}/reports/progress.csv -> 200, content type text/csv, Content-Disposition "attachment".
  Header row exactly: learner_name,email,status,enrolled_at,progress_percent,is_complete.
  One row per enrollment (active and dropped). Cells starting with =, +, - or @ get a leading apostrophe.
- Allowed: the course's instructor, an assigned assistant, an admin. Other instructors and students: 403
  (detail "You do not have permission to do this" for the other instructor). Logged out: 401.
"""

from datetime import UTC, datetime

import pytest

from tests.conftest_phase2 import *
from tests.phase2_helpers import post_staff
from tests.phase5_helpers import (
    L,
    build_course,
    csv_rows,
    delete_enroll,
    enrolled_learner,
    get_progress_csv,
    get_summary,
    new_complete,
)

PERMISSION_MESSAGE = "You do not have permission to do this"
CSV_HEADER = [
    "learner_name",
    "email",
    "status",
    "enrolled_at",
    "progress_percent",
    "is_complete",
]


def _row_for(rows, email):
    """The CSV row for one learner, found by email."""
    matches = [row for row in rows[1:] if row[1] == email]
    assert len(matches) == 1, rows
    return matches[0]


# --- summary ---


def test_summary_with_no_enrollments_is_zero(instructor_client):
    """P5.11: a course with no enrollments gives 0 active, 0 completed and a 0.0 rate."""
    course = build_course(instructor_client, [[L("text")]])

    response = get_summary(instructor_client, course["course"]["id"])

    assert response.status_code == 200, response.text
    assert response.json() == {
        "active_enrollments": 0,
        "completed_enrollments": 0,
        "completion_rate_percent": 0.0,
        "by_day": [],
    }


def test_completion_rate_is_completed_over_active(
    instructor_client, make_client, make_user
):
    """P5.11: 1 completed out of 3 active is 33.3 percent."""
    course = build_course(instructor_client, [[L("text")]])
    finisher, _ = enrolled_learner(
        make_client, make_user, course["course"]["id"], "Finisher"
    )
    enrolled_learner(make_client, make_user, course["course"]["id"], "Second Learner")
    enrolled_learner(make_client, make_user, course["course"]["id"], "Third Learner")
    new_complete(finisher, course["lessons"][0])

    body = get_summary(instructor_client, course["course"]["id"]).json()

    assert body == {
        "active_enrollments": 3,
        "completed_enrollments": 1,
        "completion_rate_percent": 33.3,
        "by_day": [{"date": datetime.now(UTC).date().isoformat(), "enrolled": 3}],
    }


def test_dropped_learners_are_not_counted_as_active(
    instructor_client, make_client, make_user
):
    """P5.11: after one of three learners drops, active is 2 and the rate uses only the remaining learners."""
    course = build_course(instructor_client, [[L("text")]])
    finisher, _ = enrolled_learner(
        make_client, make_user, course["course"]["id"], "Finisher"
    )
    dropper, _ = enrolled_learner(
        make_client, make_user, course["course"]["id"], "Dropper"
    )
    enrolled_learner(make_client, make_user, course["course"]["id"], "Stayer")
    new_complete(finisher, course["lessons"][0])
    assert delete_enroll(dropper, course["course"]["id"]).status_code == 204

    body = get_summary(instructor_client, course["course"]["id"]).json()

    assert body["active_enrollments"] == 2
    assert body["completed_enrollments"] == 1
    assert body["completion_rate_percent"] == 50.0


def test_completion_rate_rounds_to_one_decimal(
    instructor_client, make_client, make_user
):
    """P5.11: 2 completed out of 3 active is 66.7 percent."""
    course = build_course(instructor_client, [[L("text")]])
    first, _ = enrolled_learner(make_client, make_user, course["course"]["id"], "First")
    second, _ = enrolled_learner(
        make_client, make_user, course["course"]["id"], "Second"
    )
    enrolled_learner(make_client, make_user, course["course"]["id"], "Third")
    new_complete(first, course["lessons"][0])
    new_complete(second, course["lessons"][0])

    body = get_summary(instructor_client, course["course"]["id"]).json()

    assert body["completion_rate_percent"] == 66.7
    assert body["completed_enrollments"] == 2


def test_a_learner_with_a_required_lesson_left_is_not_completed(
    instructor_client, make_client, make_user
):
    """P5.11: a learner who finished only one of two required lessons is active but not completed."""
    course = build_course(instructor_client, [[L("text"), L("text")]])
    enrolled_learner(make_client, make_user, course["course"]["id"], "Half Done")
    client, _ = enrolled_learner(make_client, make_user, course["course"]["id"], "Both")
    new_complete(client, course["lessons"][0])

    body = get_summary(instructor_client, course["course"]["id"]).json()

    assert body["active_enrollments"] == 2
    assert body["completed_enrollments"] == 0
    assert body["completion_rate_percent"] == 0.0


def test_admin_can_read_the_summary(admin_client, instructor_client):
    """P5.11: an admin can read the summary of any course."""
    course = build_course(instructor_client, [[L("text")]])

    response = get_summary(admin_client, course["course"]["id"])

    assert response.status_code == 200, response.text


def test_assigned_assistant_can_read_the_summary(
    instructor_client, assistant, assistant_client
):
    """P5.11: an assistant assigned to the course can read its summary."""
    course = build_course(instructor_client, [[L("text")]])
    staff = post_staff(instructor_client, course["course"]["id"], assistant.id)
    assert staff.status_code in (200, 201), staff.text

    response = get_summary(assistant_client, course["course"]["id"])

    assert response.status_code == 200, response.text


def test_unassigned_assistant_cannot_read_the_summary(
    instructor_client, assistant_client
):
    """P5.11: an assistant who is not assigned to the course gets 403."""
    course = build_course(instructor_client, [[L("text")]])

    response = get_summary(assistant_client, course["course"]["id"])

    assert response.status_code == 403, response.text


def test_other_instructor_gets_403_with_the_permission_message(
    instructor_client, other_instructor_client
):
    """P5.11: an instructor who does not own the course gets 403 "You do not have permission to do this"."""
    course = build_course(instructor_client, [[L("text")]])

    response = get_summary(other_instructor_client, course["course"]["id"])

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == PERMISSION_MESSAGE


def test_student_gets_403_on_the_summary(instructor_client, make_client, make_user):
    """P5.11: a student gets 403 on a course summary."""
    course = build_course(instructor_client, [[L("text")]])
    client, _ = enrolled_learner(make_client, make_user, course["course"]["id"])

    response = get_summary(client, course["course"]["id"])

    assert response.status_code == 403, response.text


def test_anonymous_summary_is_401(instructor_client, client):
    """P5.11: a logged-out visitor gets 401 on the summary."""
    course = build_course(instructor_client, [[L("text")]])

    response = get_summary(client, course["course"]["id"])

    assert response.status_code == 401, response.text


def test_summary_for_an_unknown_course_is_404(instructor_client):
    """P5.11: a course id that does not exist gives 404."""
    response = get_summary(instructor_client, 999_999)

    assert response.status_code == 404, response.text


# --- progress CSV ---


def test_progress_csv_is_sent_as_an_attachment(instructor_client):
    """P5.11: the CSV has a text/csv content type and an attachment disposition."""
    course = build_course(instructor_client, [[L("text")]])

    response = get_progress_csv(instructor_client, course["course"]["id"])

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]


def test_progress_csv_header_row_is_exact(instructor_client):
    """P5.11: the first row is the documented header, in order."""
    course = build_course(instructor_client, [[L("text")]])

    rows = csv_rows(get_progress_csv(instructor_client, course["course"]["id"]))

    assert rows[0] == CSV_HEADER


def test_progress_csv_has_no_data_rows_without_enrollments(instructor_client):
    """P5.11: with no enrollments the file is just the header row."""
    course = build_course(instructor_client, [[L("text")]])

    rows = csv_rows(get_progress_csv(instructor_client, course["course"]["id"]))

    assert rows == [CSV_HEADER]


def test_progress_csv_has_one_row_per_enrollment_including_dropped(
    instructor_client, make_client, make_user
):
    """P5.11: two active and one dropped learner give three data rows, and the dropped one says dropped."""
    course = build_course(instructor_client, [[L("text")]])
    enrolled_learner(make_client, make_user, course["course"]["id"], "Active One")
    enrolled_learner(make_client, make_user, course["course"]["id"], "Active Two")
    dropper, dropped_user = enrolled_learner(
        make_client, make_user, course["course"]["id"], "Dropped One"
    )
    assert delete_enroll(dropper, course["course"]["id"]).status_code == 204

    rows = csv_rows(get_progress_csv(instructor_client, course["course"]["id"]))

    data = rows[1:]
    assert len(data) == 3
    assert _row_for(rows, dropped_user.email)[2] == "dropped"
    assert sorted(row[2] for row in data) == ["active", "active", "dropped"]


def test_progress_csv_row_values_for_a_learner(
    instructor_client, make_client, make_user
):
    """P5.11: a learner with one of two required lessons done shows active, a non-empty enrolled_at, 50 and False."""
    course = build_course(instructor_client, [[L("text"), L("text")]])
    client, user = enrolled_learner(
        make_client, make_user, course["course"]["id"], "Ada Lovelace"
    )
    new_complete(client, course["lessons"][0])

    rows = csv_rows(get_progress_csv(instructor_client, course["course"]["id"]))

    row = _row_for(rows, user.email)
    assert row[0] == "Ada Lovelace"
    assert row[2] == "active"
    assert row[3] != ""
    assert row[4] == "50"
    assert row[5].lower() in ("false", "no", "0")


def test_progress_csv_shows_each_learners_own_percent(
    instructor_client, make_client, make_user
):
    """P5.11: the percent column is per learner. A learner with nothing done shows 0."""
    course = build_course(instructor_client, [[L("text")]])
    client, done_user = enrolled_learner(
        make_client, make_user, course["course"]["id"], "Done Learner"
    )
    _, idle_user = enrolled_learner(
        make_client, make_user, course["course"]["id"], "Idle Learner"
    )
    new_complete(client, course["lessons"][0])

    rows = csv_rows(get_progress_csv(instructor_client, course["course"]["id"]))

    assert _row_for(rows, done_user.email)[4] == "100"
    assert _row_for(rows, idle_user.email)[4] == "0"


@pytest.mark.parametrize("name", ["=cmd", "+cmd", "-cmd", "@cmd"])
def test_progress_csv_escapes_names_that_start_with_a_formula_character(
    instructor_client, make_client, make_user, name
):
    """P5.11: a learner name starting with =, +, - or @ is written with a leading apostrophe."""
    course = build_course(instructor_client, [[L("text")]])
    _, user = enrolled_learner(make_client, make_user, course["course"]["id"], name)

    rows = csv_rows(get_progress_csv(instructor_client, course["course"]["id"]))

    assert _row_for(rows, user.email)[0] == "'" + name


def test_progress_csv_leaves_ordinary_names_unchanged(
    instructor_client, make_client, make_user
):
    """P5.11: a name that does not start with a formula character is written as it is."""
    course = build_course(instructor_client, [[L("text")]])
    _, user = enrolled_learner(
        make_client, make_user, course["course"]["id"], "Plain Name"
    )

    rows = csv_rows(get_progress_csv(instructor_client, course["course"]["id"]))

    assert _row_for(rows, user.email)[0] == "Plain Name"


def test_assigned_assistant_can_download_the_progress_csv(
    instructor_client, assistant, assistant_client
):
    """P5.11: an assigned assistant can download the progress CSV."""
    course = build_course(instructor_client, [[L("text")]])
    staff = post_staff(instructor_client, course["course"]["id"], assistant.id)
    assert staff.status_code in (200, 201), staff.text

    response = get_progress_csv(assistant_client, course["course"]["id"])

    assert response.status_code == 200, response.text


def test_admin_can_download_the_progress_csv(admin_client, instructor_client):
    """P5.11: an admin can download the progress CSV of any course."""
    course = build_course(instructor_client, [[L("text")]])

    response = get_progress_csv(admin_client, course["course"]["id"])

    assert response.status_code == 200, response.text


def test_other_instructor_cannot_download_the_progress_csv(
    instructor_client, other_instructor_client
):
    """P5.11: an instructor who does not own the course gets 403 on the CSV."""
    course = build_course(instructor_client, [[L("text")]])

    response = get_progress_csv(other_instructor_client, course["course"]["id"])

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == PERMISSION_MESSAGE


def test_student_cannot_download_the_progress_csv(
    instructor_client, make_client, make_user
):
    """P5.11: a student gets 403 on the progress CSV."""
    course = build_course(instructor_client, [[L("text")]])
    client, _ = enrolled_learner(make_client, make_user, course["course"]["id"])

    response = get_progress_csv(client, course["course"]["id"])

    assert response.status_code == 403, response.text


def test_anonymous_progress_csv_is_401(instructor_client, client):
    """P5.11: a logged-out visitor gets 401 on the progress CSV."""
    course = build_course(instructor_client, [[L("text")]])

    response = get_progress_csv(client, course["course"]["id"])

    assert response.status_code == 401, response.text
