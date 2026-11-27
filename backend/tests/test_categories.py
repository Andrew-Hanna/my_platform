"""Tests for categories (C2.1): admins manage categories, and anyone can read the list."""

import pytest
from sqlalchemy.exc import IntegrityError

from tests.conftest_phase2 import *
from tests.helpers import post_with_csrf
from tests.phase2_helpers import delete_with_csrf, make_category, new_course


def test_admin_creates_a_category(admin_client):
    """C2.1: an admin creates a category and it shows up in the list."""
    response = post_with_csrf(admin_client, "/categories", json={"name": "Programming"})

    assert response.status_code == 201
    names = [item["name"] for item in admin_client.get("/categories").json()]
    assert "Programming" in names


def test_category_list_is_public(client, db_session):
    """C2.1: a logged-out visitor can read the category list with id, name and slug."""
    make_category(db_session, "Programming")

    response = client.get("/categories")

    assert response.status_code == 200
    item = response.json()[0]
    assert {"id", "name", "slug"} <= set(item)
    assert item["name"] == "Programming"


def test_duplicate_category_name_is_409(admin_client):
    """C2.1: two categories cannot have the same name."""
    first = post_with_csrf(admin_client, "/categories", json={"name": "Programming"})
    assert first.status_code == 201

    second = post_with_csrf(admin_client, "/categories", json={"name": "Programming"})

    assert second.status_code == 409


def test_student_cannot_create_a_category(student_client):
    """C2.1: a student gets 403 when creating a category."""
    response = post_with_csrf(student_client, "/categories", json={"name": "Art"})

    assert response.status_code == 403


def test_instructor_cannot_create_a_category(instructor_client):
    """C2.1: only an admin can create categories, so an instructor gets 403."""
    response = post_with_csrf(instructor_client, "/categories", json={"name": "Art"})

    assert response.status_code == 403


def test_anonymous_visitor_cannot_create_a_category(client):
    """C2.1: a logged-out visitor gets 401 when creating a category."""
    response = post_with_csrf(client, "/categories", json={"name": "Art"})

    assert response.status_code == 401


def test_category_name_is_unique_in_the_database(db_session):
    """C2.1: the Category table itself refuses a second row with the same name."""
    make_category(db_session, "Programming")

    with pytest.raises(IntegrityError):
        make_category(db_session, "Programming")


def test_deleting_a_category_in_use_is_409(admin_client, instructor_client, db_session):
    """C2.1: a category that a course uses cannot be deleted, and the message says to reassign first."""
    category = make_category(db_session, "Programming")
    new_course(instructor_client, category_id=category.id)

    response = delete_with_csrf(admin_client, f"/categories/{category.id}")

    assert response.status_code == 409
    assert "reassign" in response.json()["detail"].lower()


def test_deleting_an_unused_category_is_204(admin_client, db_session):
    """C2.1: an admin can delete a category that no course uses."""
    category = make_category(db_session, "Art")

    response = delete_with_csrf(admin_client, f"/categories/{category.id}")

    assert response.status_code == 204
    names = [item["name"] for item in admin_client.get("/categories").json()]
    assert "Art" not in names


def test_student_cannot_delete_a_category(student_client, db_session):
    """C2.1: a student gets 403 when deleting a category."""
    category = make_category(db_session, "Art")

    response = delete_with_csrf(student_client, f"/categories/{category.id}")

    assert response.status_code == 403
