"""Tests for the admin user list and role changes (P5.8 admin users, audit log, role effect on next request).

Contract these tests assume (tests/phase5_helpers.py lists the helpers):
- GET /admin/users?q=&role=&page=1&page_size=50, admin only (403 for other roles, 401 logged out).
  200 {"items": [{"id","name","email","role","status","created_at"}], "total", "page", "page_size"}.
  q matches name or email, case-insensitively. role is an exact match. page_size above 100 is 422.
- PATCH /admin/users/{id}/role with {"role": "assistant"|"instructor"|"admin"|"student"}, admin only.
  200 {"id", "role"}. Other values: 422. Own role: 409 "You cannot change your own role". Unknown user: 404.
  A successful change writes one audit_log row: action "user.role_changed", target_type "user",
  target_id, meta {"from": old, "to": new}, actor_id = the admin. Refused changes write nothing.
- A role change applies on the user's next request, using the same login cookie.
"""

import pytest

from tests.conftest_phase2 import *
from tests.phase2_helpers import logged_in_client
from tests.phase5_helpers import (
    audit_rows,
    bulk_users,
    get_admin_users,
    patch_role,
)

USER_KEYS = {"id", "name", "email", "role", "status", "created_at"}
SELF_CHANGE = "You cannot change your own role"


def _ids(response):
    """The user ids in a list response, in order."""
    return [item["id"] for item in response.json()["items"]]


# --- listing ---


def test_admin_lists_users_with_the_documented_fields(admin_client, admin):
    """P5.8: the list has items, total, page and page_size. Each item has the documented fields and no password."""
    response = get_admin_users(admin_client)

    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"items", "total", "page", "page_size"}
    assert body["total"] == 1
    assert body["page"] == 1
    assert body["page_size"] == 50
    item = body["items"][0]
    assert set(item) == USER_KEYS
    assert item["id"] == admin.id
    assert "password_hash" not in item


@pytest.mark.parametrize("role", ["instructor", "assistant", "student"])
def test_non_admin_cannot_list_users(make_client, make_user, role):
    """P5.8: instructors, assistants and students get 403 on the admin user list."""
    client = logged_in_client(make_client, make_user(role=role))

    response = get_admin_users(client)

    assert response.status_code == 403, response.text


def test_anonymous_cannot_list_users(client):
    """P5.8: a logged-out visitor gets 401 on the admin user list."""
    response = get_admin_users(client)

    assert response.status_code == 401, response.text


def test_search_matches_the_name_case_insensitively(admin_client, make_user):
    """P5.8: q=LOVELACE finds the user whose name is "Ada Lovelace" and leaves out others."""
    ada = make_user(role="student", name="Ada Lovelace", email="ada@example.com")
    make_user(role="student", name="Grace Hopper", email="grace@example.com")

    response = get_admin_users(admin_client, q="LOVELACE")

    assert response.status_code == 200, response.text
    assert _ids(response) == [ada.id]
    assert response.json()["total"] == 1


def test_search_matches_the_email(admin_client, make_user):
    """P5.8: q matches part of an email address."""
    quill = make_user(role="student", name="Zed Quill", email="zed.quill@example.com")
    make_user(role="student", name="Other Person", email="other@example.com")

    response = get_admin_users(admin_client, q="quill")

    assert _ids(response) == [quill.id]


def test_role_filter_is_an_exact_match(admin_client, make_user):
    """P5.8: role=instructor returns only instructors, not students or assistants."""
    teacher = make_user(role="instructor", name="Teacher One")
    make_user(role="student", name="Learner One")
    make_user(role="assistant", name="Helper One")

    response = get_admin_users(admin_client, role="instructor")

    assert response.status_code == 200, response.text
    assert _ids(response) == [teacher.id]
    assert all(item["role"] == "instructor" for item in response.json()["items"])


def test_search_and_role_filter_combine(admin_client, make_user):
    """P5.8: q and role together return only users who match both."""
    ada_student = make_user(role="student", name="Ada Student")
    make_user(role="instructor", name="Ada Teacher")
    make_user(role="student", name="Grace Student")

    response = get_admin_users(admin_client, q="ada", role="student")

    assert _ids(response) == [ada_student.id]


def test_search_with_no_match_gives_an_empty_list(admin_client):
    """P5.8: a search that matches nobody gives items [] and total 0."""
    response = get_admin_users(admin_client, q="no-such-person-xyz")

    assert response.status_code == 200, response.text
    assert response.json()["items"] == []
    assert response.json()["total"] == 0


def test_page_size_above_100_is_refused(admin_client):
    """P5.8: page_size 101 gives 422, and 100 is allowed."""
    assert get_admin_users(admin_client, page_size=101).status_code == 422
    assert get_admin_users(admin_client, page_size=100).status_code == 200


def test_paging_through_200_users(admin_client, admin, db_session):
    """P5.8: with 200 users in total, page 2 of size 50 gives 50 users that are not on page 1."""
    bulk_users(db_session, 199)

    first = get_admin_users(admin_client, page=1, page_size=50)
    second = get_admin_users(admin_client, page=2, page_size=50)

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["total"] == 200
    assert second.json()["total"] == 200
    assert second.json()["page"] == 2
    assert len(_ids(first)) == 50
    assert len(_ids(second)) == 50
    assert set(_ids(first)).isdisjoint(_ids(second))


def test_default_page_is_page_one_of_fifty(admin_client, db_session):
    """P5.8: with no paging parameters the list is page 1 with 50 items."""
    bulk_users(db_session, 99)

    response = get_admin_users(admin_client)

    body = response.json()
    assert body["page"] == 1
    assert body["page_size"] == 50
    assert len(body["items"]) == 50
    assert body["total"] == 100


# --- changing roles ---


@pytest.mark.parametrize("new_role", ["assistant", "instructor", "admin", "student"])
def test_admin_changes_a_users_role(admin_client, make_user, db_session, new_role):
    """P5.8: PATCH /admin/users/{id}/role with a valid role returns 200 {id, role} and saves the role."""
    from tests.helpers import user_by_email

    target = make_user(role="student", email="target@example.com")

    response = patch_role(admin_client, target.id, new_role)

    assert response.status_code == 200, response.text
    assert response.json() == {"id": target.id, "role": new_role}
    assert user_by_email(db_session, "target@example.com").role == new_role


def test_an_invalid_role_is_422_and_the_role_is_unchanged(
    admin_client, make_user, db_session
):
    """P5.8: a role outside the four allowed values gives 422 and the stored role does not change."""
    from tests.helpers import user_by_email

    target = make_user(role="student", email="target@example.com")

    response = patch_role(admin_client, target.id, "superuser")

    assert response.status_code == 422, response.text
    assert user_by_email(db_session, "target@example.com").role == "student"


@pytest.mark.parametrize("fixture_name", ["instructor_client", "assistant_client"])
def test_non_admin_cannot_change_roles(
    request, make_user, instructor_client, fixture_name, db_session
):
    """P5.8: an instructor or assistant gets 403 and the target's role stays the same."""
    from tests.helpers import user_by_email

    target = make_user(role="student", email="target@example.com")
    caller = request.getfixturevalue(fixture_name)

    response = patch_role(caller, target.id, "admin")

    assert response.status_code == 403, response.text
    assert user_by_email(db_session, "target@example.com").role == "student"


def test_admin_cannot_change_their_own_role(admin_client, admin, db_session):
    """P5.8: changing your own role gives 409 "You cannot change your own role" and the role stays admin."""
    response = patch_role(admin_client, admin.id, "student")

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == SELF_CHANGE
    assert audit_rows(db_session, "user.role_changed") == []


def test_changing_an_unknown_user_is_404(admin_client):
    """P5.8: a user id that does not exist gives 404."""
    response = patch_role(admin_client, 999_999, "instructor")

    assert response.status_code == 404, response.text


def test_a_role_change_writes_one_audit_row(admin_client, admin, make_user, db_session):
    """P5.8: a successful change writes one audit row with the admin as actor and from/to in meta."""
    target = make_user(role="student")

    response = patch_role(admin_client, target.id, "assistant")

    assert response.status_code == 200, response.text
    rows = audit_rows(db_session, "user.role_changed")
    assert len(rows) == 1
    row = rows[0]
    assert row["actor_id"] == admin.id
    assert row["target_type"] == "user"
    # target_id may be stored as text, so compare as strings.
    assert str(row["target_id"]) == str(target.id)
    assert row["meta"] == {"from": "student", "to": "assistant"}
    assert row["created_at"] is not None


def test_each_successful_change_writes_its_own_audit_row(
    admin_client, make_user, db_session
):
    """P5.8: two role changes give two audit rows, in order, with their own from and to values."""
    target = make_user(role="student")

    patch_role(admin_client, target.id, "instructor")
    patch_role(admin_client, target.id, "admin")

    rows = audit_rows(db_session, "user.role_changed")
    assert [row["meta"] for row in rows] == [
        {"from": "student", "to": "instructor"},
        {"from": "instructor", "to": "admin"},
    ]


def test_refused_changes_write_no_audit_row(admin_client, admin, make_user, db_session):
    """P5.8: a self change, an invalid role and an unknown user each leave the audit log untouched."""
    target = make_user(role="student")

    patch_role(admin_client, admin.id, "student")
    patch_role(admin_client, target.id, "superuser")
    patch_role(admin_client, 999_999, "instructor")

    assert audit_rows(db_session, "user.role_changed") == []


def test_promoted_user_gets_admin_access_on_their_next_request(
    admin_client, make_client, make_user
):
    """P5.8: a user who is promoted to admin can open the admin list on their next request, without logging in again."""
    teacher = make_user(role="instructor", name="Promoted Person")
    teacher_client = logged_in_client(make_client, teacher)
    assert get_admin_users(teacher_client).status_code == 403

    assert patch_role(admin_client, teacher.id, "admin").status_code == 200

    response = get_admin_users(teacher_client)
    assert response.status_code == 200, response.text


def test_demoted_user_loses_admin_access_on_their_next_request(
    admin_client, make_client, make_user
):
    """P5.8: an admin who is demoted gets 403 on their next request with the same login cookie."""
    second_admin = make_user(role="admin", name="Second Admin")
    second_client = logged_in_client(make_client, second_admin)
    assert get_admin_users(second_client).status_code == 200

    assert patch_role(admin_client, second_admin.id, "student").status_code == 200

    response = get_admin_users(second_client)
    assert response.status_code == 403, response.text
