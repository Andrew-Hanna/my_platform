"""Phase 5b: admins rename categories, and deleting a category in use can move its courses first."""

from tests.conftest_phase2 import *
from tests.phase2_helpers import (
    delete_with_csrf,
    make_category,
    new_course,
    patch_with_csrf,
)


def _category_names(client):
    response = client.get("/categories")
    assert response.status_code == 200, response.text
    return [item["name"] for item in response.json()]


# --- PATCH /categories/{id}: rename ---


def test_admin_renames_a_category_and_the_slug_follows(admin_client, db_session):
    """Rename: PATCH returns 200 with id, new name and new slug, and the list shows the new name."""
    category = make_category(db_session, "Programming")

    response = patch_with_csrf(
        admin_client, f"/categories/{category.id}", {"name": "Web Design"}
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "id": category.id,
        "name": "Web Design",
        "slug": "web-design",
    }
    names = _category_names(admin_client)
    assert "Web Design" in names
    assert "Programming" not in names


def test_renaming_a_category_to_its_own_name_is_allowed(admin_client, db_session):
    """Rename: a category may keep its current name, so the PATCH returns 200."""
    category = make_category(db_session, "Programming")

    response = patch_with_csrf(
        admin_client, f"/categories/{category.id}", {"name": "Programming"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Programming"


def test_blank_category_name_is_422(admin_client, db_session):
    """Rename: a blank name returns 422 "Name is required"."""
    category = make_category(db_session, "Programming")

    response = patch_with_csrf(
        admin_client, f"/categories/{category.id}", {"name": "   "}
    )

    assert response.status_code == 422, response.text
    assert response.json()["detail"] == "Name is required"


def test_rename_to_a_name_another_category_uses_is_409(admin_client, db_session):
    """Rename: a name already used by another category returns 409 with the duplicate message."""
    make_category(db_session, "Programming")
    other = make_category(db_session, "Design")

    response = patch_with_csrf(
        admin_client, f"/categories/{other.id}", {"name": "Programming"}
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "A category with this name already exists"


def test_renaming_an_unknown_category_is_404(admin_client):
    """Rename: an unknown category id returns 404 "Category not found"."""
    response = patch_with_csrf(admin_client, "/categories/999999", {"name": "Art"})

    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "Category not found"


def test_instructor_cannot_rename_a_category(instructor_client, db_session):
    """Rename: only an admin may rename, so an instructor gets 403."""
    category = make_category(db_session, "Programming")

    response = patch_with_csrf(
        instructor_client, f"/categories/{category.id}", {"name": "Art"}
    )

    assert response.status_code == 403, response.text


def test_student_cannot_rename_a_category(student_client, db_session):
    """Rename: a student gets 403."""
    category = make_category(db_session, "Programming")

    response = patch_with_csrf(
        student_client, f"/categories/{category.id}", {"name": "Art"}
    )

    assert response.status_code == 403, response.text


def test_anonymous_visitor_cannot_rename_a_category(client, db_session):
    """Rename: a logged-out visitor gets 401."""
    category = make_category(db_session, "Programming")

    response = patch_with_csrf(client, f"/categories/{category.id}", {"name": "Art"})

    assert response.status_code == 401, response.text


# --- DELETE /categories/{id}?move_to=... ---


def test_delete_with_move_to_moves_every_course_then_deletes(
    admin_client, instructor_client, db_session
):
    """Move and delete: move_to moves all courses to the target, then the category is removed (204)."""
    old = make_category(db_session, "Programming")
    target = make_category(db_session, "Design")
    first = new_course(instructor_client, title="Intro One", category_id=old.id)
    second = new_course(instructor_client, title="Intro Two", category_id=old.id)

    response = delete_with_csrf(
        admin_client, f"/categories/{old.id}?move_to={target.id}"
    )

    assert response.status_code == 204, response.text
    assert _category_names(admin_client) == ["Design"]
    for course in (first, second):
        moved = instructor_client.get(f"/courses/{course['id']}")
        assert moved.status_code == 200, moved.text
        assert moved.json()["category_id"] == target.id


def test_move_to_the_same_category_is_422(admin_client, instructor_client, db_session):
    """Move and delete: move_to equal to the category being deleted returns 422 and deletes nothing."""
    old = make_category(db_session, "Programming")
    course = new_course(instructor_client, category_id=old.id)

    response = delete_with_csrf(admin_client, f"/categories/{old.id}?move_to={old.id}")

    assert response.status_code == 422, response.text
    assert response.json()["detail"] == "Choose a different category"
    assert "Programming" in _category_names(admin_client)
    assert (
        instructor_client.get(f"/courses/{course['id']}").json()["category_id"]
        == old.id
    )


def test_move_to_an_unknown_category_is_404(
    admin_client, instructor_client, db_session
):
    """Move and delete: an unknown move_to id returns 404 "Target category not found" and deletes nothing."""
    old = make_category(db_session, "Programming")
    course = new_course(instructor_client, category_id=old.id)

    response = delete_with_csrf(admin_client, f"/categories/{old.id}?move_to=999999")

    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "Target category not found"
    assert "Programming" in _category_names(admin_client)
    assert (
        instructor_client.get(f"/courses/{course['id']}").json()["category_id"]
        == old.id
    )
