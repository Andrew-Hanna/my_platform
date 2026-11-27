"""Fixtures for the Phase 2 tests (catalog and course authoring).

pytest does not load this file on its own. Each Phase 2 test file imports the
fixtures it uses, for example:

    from tests.conftest_phase2 import instructor_client  # noqa: F401
"""

import pytest

from tests.phase2_helpers import logged_in_client

__all__ = [
    "admin",
    "admin_client",
    "assistant",
    "assistant_client",
    "instructor",
    "instructor_client",
    "other_instructor",
    "other_instructor_client",
    "student",
    "student_client",
]


@pytest.fixture
def admin(make_user):
    """An admin user."""
    return make_user(role="admin", name="Site Admin")


@pytest.fixture
def instructor(make_user):
    """The instructor who owns the main test course."""
    return make_user(role="instructor", name="Ada Lovelace")


@pytest.fixture
def other_instructor(make_user):
    """A second instructor. Their courses must be off limits to the first instructor."""
    return make_user(role="instructor", name="Grace Hopper")


@pytest.fixture
def assistant(make_user):
    """An assistant. Tests assign them to a course with POST /courses/{id}/staff."""
    return make_user(role="assistant", name="Alan Turing")


@pytest.fixture
def student(make_user):
    """A student, who must never be able to author courses."""
    return make_user(role="student", name="Sam Student")


@pytest.fixture
def admin_client(make_client, admin):
    """A client logged in as the admin."""
    return logged_in_client(make_client, admin)


@pytest.fixture
def instructor_client(make_client, instructor):
    """A client logged in as the instructor."""
    return logged_in_client(make_client, instructor)


@pytest.fixture
def other_instructor_client(make_client, other_instructor):
    """A client logged in as the second instructor."""
    return logged_in_client(make_client, other_instructor)


@pytest.fixture
def assistant_client(make_client, assistant):
    """A client logged in as the assistant."""
    return logged_in_client(make_client, assistant)


@pytest.fixture
def student_client(make_client, student):
    """A client logged in as the student."""
    return logged_in_client(make_client, student)
