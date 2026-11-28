"""Tests for booklets: units, PDF upload, private storage, per-booklet access, viewer links, and the catalog (B3b.1 to B3b.5, B3b.7, BK-3, BK-5).

Contract these tests assume (the app code does not exist yet):
- POST /booklets (instructor, admin) creates a booklet: 201, {id, title, description, status}.
- GET /booklets/{id} returns the booklet with "units" in position order.
- POST /booklets/{id}/publish makes it appear in the catalog: 200.
- GET /booklets is the catalog: published booklets only, each with units (titles, no file keys).
- POST /booklets/{id}/units adds a unit {title, position}: 201.
- POST /booklets/{id}/units/{unit_id}/file uploads one PDF, multipart field "file":
  200 on success, 415 "Only PDF files are allowed" for other types, 413 when over booklet_max_bytes.
- Who may upload or grant: the booklet owner (instructor), an assistant assigned with
  POST /booklets/{id}/staff, or an admin. Other instructors get 403, students get 403.
- POST /booklets/{id}/access {user_id, reason} grants a student access to that booklet only: 201.
- POST /booklets/{id}/access/{student_id}/revoke: 204.
- POST /booklets/{id}/units/{unit_id}/read-link returns 200 {"url": ..., "expires_in": 300}
  for a student with access; 403 otherwise. The url is a relative path that contains
  "/units/{unit_id}/" and a token. A GET on that url returns the PDF bytes with
  Content-Type application/pdf, Content-Disposition inline, and Cache-Control no-store, private.
  An expired link returns 403.
- GET /me/booklets lists the booklets granted to the caller.
- Link expiry clock: app.services.booklets.now() (tests replace it with set_booklet_clock).
- Size limit: settings field booklet_max_bytes, read from the environment variable BOOKLET_MAX_BYTES.
- File storage: app.adapters.storage.get_file_storage. Tests override it with LocalFileStorage(tmp_path).
"""

import pytest

from tests.conftest_phase2 import *
from tests.helpers import csrf_headers
from tests.phase3b_helpers import (
    SMALL_LIMIT,
    booklet_unit_row,
    booklet_with_two_units,
    get_booklet,
    get_catalog,
    get_my_booklets,
    new_booklet,
    new_booklet_grant,
    new_read_link,
    new_unit,
    new_unit_file,
    pdf_bytes,
    post_booklet,
    post_booklet_grant,
    post_booklet_revoke,
    post_booklet_staff,
    post_read_link,
    post_unit_file,
    set_booklet_clock,
    swap_unit_in_link,
)


@pytest.fixture(autouse=True)
def private_storage(tmp_path):
    """Keep booklet files in a temporary folder, never in the real uploads folder. Yields the folder."""
    from app.adapters.storage import LocalFileStorage, get_file_storage
    from app.main import app

    app.dependency_overrides[get_file_storage] = lambda: LocalFileStorage(tmp_path)
    yield tmp_path
    app.dependency_overrides.pop(get_file_storage, None)


@pytest.fixture
def small_upload_limit(monkeypatch):
    """Lower the booklet upload limit to SMALL_LIMIT bytes for one test."""
    from app.config import cached_settings

    monkeypatch.setenv("BOOKLET_MAX_BYTES", str(SMALL_LIMIT))
    cached_settings.cache_clear()
    yield SMALL_LIMIT
    cached_settings.cache_clear()


# --- B3b.1: create a booklet and its units ---


def test_instructor_creates_a_booklet_with_title_and_description(instructor_client):
    """B3b.1: POST /booklets returns 201 with the title and description."""
    response = post_booklet(
        instructor_client, title="Python Basics", description="Month one notes."
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["title"] == "Python Basics"
    assert body["description"] == "Month one notes."


def test_admin_can_create_a_booklet(admin_client):
    """B3b.1: admins may create booklets too."""
    response = post_booklet(admin_client)

    assert response.status_code == 201, response.text


def test_units_come_back_in_position_order(instructor_client):
    """B3b.1: units are added with a title and position, and the booklet lists them in order."""
    booklet = new_booklet(instructor_client)
    new_unit(instructor_client, booklet["id"], title="Unit 2", position=2)
    new_unit(instructor_client, booklet["id"], title="Unit 1", position=1)

    response = get_booklet(instructor_client, booklet["id"])

    assert response.status_code == 200, response.text
    units = response.json()["units"]
    assert [unit["title"] for unit in units] == ["Unit 1", "Unit 2"]
    assert [unit["position"] for unit in units] == [1, 2]


def test_student_cannot_create_a_booklet(student_client):
    """B3b.1: a student gets 403 when creating a booklet."""
    response = post_booklet(student_client)

    assert response.status_code == 403


def test_visitor_must_log_in_to_create_a_booklet(client):
    """B3b.1: an anonymous visitor gets 401 when creating a booklet."""
    response = post_booklet(client)

    assert response.status_code == 401


# --- B3b.3: upload a PDF for a unit ---


def test_pdf_upload_is_accepted(instructor_client):
    """B3b.3: a PDF with the right content type and a %PDF signature is saved (200)."""
    booklet = new_booklet(instructor_client)
    unit = new_unit(instructor_client, booklet["id"])

    response = post_unit_file(instructor_client, booklet["id"], unit["id"])

    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    ("data", "content_type", "filename"),
    [
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 120, "image/png", "scan.png"),
        (b"Just some notes, not a PDF.", "text/plain", "notes.txt"),
    ],
)
def test_non_pdf_file_is_rejected_with_415(
    instructor_client, data, content_type, filename
):
    """B3b.3: a PNG or a text file is refused with 415 and the PDF-only message."""
    booklet = new_booklet(instructor_client)
    unit = new_unit(instructor_client, booklet["id"])

    response = instructor_client.post(
        f"/booklets/{booklet['id']}/units/{unit['id']}/file",
        files={"file": (filename, data, content_type)},
        headers=csrf_headers(instructor_client),
    )

    assert response.status_code == 415, response.text
    assert response.json()["detail"] == "Only PDF files are allowed"


def test_pdf_content_type_with_non_pdf_bytes_is_rejected(instructor_client):
    """B3b.3: the content type alone is not enough; the bytes must start with %PDF."""
    booklet = new_booklet(instructor_client)
    unit = new_unit(instructor_client, booklet["id"])

    response = post_unit_file(
        instructor_client,
        booklet["id"],
        unit["id"],
        data=b"\x89PNG\r\n\x1a\n" + b"\x00" * 120,
        content_type="application/pdf",
    )

    assert response.status_code == 415, response.text


def test_pdf_bigger_than_the_limit_is_413(instructor_client, small_upload_limit):
    """B3b.3: a file over booklet_max_bytes is refused with 413."""
    booklet = new_booklet(instructor_client)
    unit = new_unit(instructor_client, booklet["id"])
    too_big = pdf_bytes() + b"0" * (small_upload_limit + 1)

    response = post_unit_file(
        instructor_client, booklet["id"], unit["id"], data=too_big
    )

    assert response.status_code == 413, response.text


def test_assigned_assistant_can_upload_a_unit_file(
    instructor_client, assistant_client, assistant
):
    """B3b.3 and BK-2: an assistant assigned to the booklet may upload its unit files."""
    booklet = new_booklet(instructor_client)
    unit = new_unit(instructor_client, booklet["id"])
    assert (
        post_booklet_staff(instructor_client, booklet["id"], assistant.id).status_code
        == 201
    )

    response = post_unit_file(assistant_client, booklet["id"], unit["id"])

    assert response.status_code == 200, response.text


def test_other_instructor_cannot_upload_a_unit_file(
    instructor_client, other_instructor_client
):
    """B3b.3: only the owner, an assigned assistant, or an admin may upload; another instructor gets 403."""
    booklet = new_booklet(instructor_client)
    unit = new_unit(instructor_client, booklet["id"])

    response = post_unit_file(other_instructor_client, booklet["id"], unit["id"])

    assert response.status_code == 403


def test_student_cannot_upload_a_unit_file(instructor_client, student_client):
    """B3b.3: a student gets 403 when uploading a unit file."""
    booklet = new_booklet(instructor_client)
    unit = new_unit(instructor_client, booklet["id"])

    response = post_unit_file(student_client, booklet["id"], unit["id"])

    assert response.status_code == 403


# --- B3b.2: private storage with no public URL ---


def test_uploaded_file_is_saved_under_a_private_key(
    instructor_client, db_session, private_storage
):
    """B3b.2: the unit row keeps a file_key, and the bytes are readable only through the storage object."""
    from app.adapters.storage import LocalFileStorage

    booklet = new_booklet(instructor_client)
    unit = new_unit(instructor_client, booklet["id"])
    data = pdf_bytes("private")
    new_unit_file(instructor_client, booklet["id"], unit["id"], data)

    key = booklet_unit_row(db_session, unit["id"]).file_key

    assert key
    assert LocalFileStorage(private_storage).read(key) == data


def test_booklet_file_is_not_served_under_media(instructor_client, db_session):
    """B3b.2: the file key is not a public URL. GET /media/{key} returns 404."""
    booklet = new_booklet(instructor_client)
    unit = new_unit(instructor_client, booklet["id"])
    new_unit_file(instructor_client, booklet["id"], unit["id"])
    key = booklet_unit_row(db_session, unit["id"]).file_key

    response = instructor_client.get(f"/media/{key}")

    assert response.status_code == 404


# --- B3b.4: access is granted per booklet ---


def test_grant_for_one_booklet_does_not_open_another(
    instructor_client, student_client, student
):
    """B3b.4: a student granted booklet A sees A in their list, and B (same owner) is not opened."""
    booklet_a, unit_a, _ = booklet_with_two_units(instructor_client)
    booklet_b, unit_b, _ = booklet_with_two_units(instructor_client)
    new_booklet_grant(instructor_client, booklet_a["id"], student.id)

    granted = get_my_booklets(student_client)
    assert granted.status_code == 200, granted.text
    ids = [item["id"] for item in granted.json()]
    assert booklet_a["id"] in ids
    assert booklet_b["id"] not in ids

    assert new_read_link(student_client, booklet_a["id"], unit_a["id"])
    assert (
        post_read_link(student_client, booklet_b["id"], unit_b["id"]).status_code == 403
    )


# --- B3b.5: short-lived viewer links ---


def test_student_with_access_gets_a_read_link(
    instructor_client, student_client, student
):
    """B3b.5: a student with access gets a URL and expires_in 300."""
    booklet, unit1, _ = booklet_with_two_units(instructor_client)
    new_booklet_grant(instructor_client, booklet["id"], student.id)

    link = new_read_link(student_client, booklet["id"], unit1["id"])

    assert link["url"]
    assert link["expires_in"] == 300


def test_read_link_returns_the_pdf_inline(instructor_client, student_client, student):
    """B3b.5: the link's token fetches the unit's PDF bytes as application/pdf, shown inline."""
    booklet, unit1, _ = booklet_with_two_units(instructor_client)
    new_booklet_grant(instructor_client, booklet["id"], student.id)
    link = new_read_link(student_client, booklet["id"], unit1["id"])

    response = student_client.get(link["url"])

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.headers["content-disposition"].startswith("inline")
    assert response.content == pdf_bytes("one")


def test_expired_read_link_returns_403(
    instructor_client, student_client, student, monkeypatch
):
    """B3b.5: once the link's 300 seconds are over, the same URL returns 403."""
    booklet, unit1, _ = booklet_with_two_units(instructor_client)
    new_booklet_grant(instructor_client, booklet["id"], student.id)
    link = new_read_link(student_client, booklet["id"], unit1["id"])

    set_booklet_clock(monkeypatch, seconds_ahead=link["expires_in"] + 1)
    response = student_client.get(link["url"])

    assert response.status_code == 403


def test_student_without_access_gets_403(instructor_client, student_client):
    """B3b.5: a student with no grant gets 403 for a read link."""
    booklet, unit1, _ = booklet_with_two_units(instructor_client)

    response = post_read_link(student_client, booklet["id"], unit1["id"])

    assert response.status_code == 403


def test_read_link_for_one_unit_cannot_open_another_unit(
    instructor_client, student_client, student
):
    """B3b.5: unit 1's token does not open unit 2, even with the unit segment changed."""
    booklet, unit1, unit2 = booklet_with_two_units(instructor_client)
    new_booklet_grant(instructor_client, booklet["id"], student.id)
    link = new_read_link(student_client, booklet["id"], unit1["id"])

    other_unit_url = swap_unit_in_link(link["url"], unit1["id"], unit2["id"])
    response = student_client.get(other_unit_url)

    assert response.status_code == 403


def test_viewer_response_is_not_cached(instructor_client, student_client, student):
    """B3b.5: the PDF response says Cache-Control: no-store, private."""
    booklet, unit1, _ = booklet_with_two_units(instructor_client)
    new_booklet_grant(instructor_client, booklet["id"], student.id)
    link = new_read_link(student_client, booklet["id"], unit1["id"])

    response = student_client.get(link["url"])

    assert response.status_code == 200, response.text
    cache_control = response.headers["cache-control"]
    assert "no-store" in cache_control
    assert "private" in cache_control


# --- BK-3: no download-enabling header ---


def test_viewer_response_has_no_attachment_disposition(
    instructor_client, student_client, student
):
    """BK-3: the viewer never asks the browser to download the file (no attachment disposition)."""
    booklet, unit1, _ = booklet_with_two_units(instructor_client)
    new_booklet_grant(instructor_client, booklet["id"], student.id)
    link = new_read_link(student_client, booklet["id"], unit1["id"])

    response = student_client.get(link["url"])

    assert response.status_code == 200, response.text
    assert "attachment" not in response.headers.get("content-disposition", "").lower()


# --- BK-5: who can grant and revoke ---


def test_instructor_can_grant_booklet_access(instructor_client, student):
    """BK-5: the booklet owner can grant a student access."""
    booklet = new_booklet(instructor_client)

    response = post_booklet_grant(instructor_client, booklet["id"], student.id)

    assert response.status_code == 201, response.text


def test_assigned_assistant_can_grant_booklet_access(
    instructor_client, assistant_client, assistant, student
):
    """BK-5: an assistant assigned to the booklet can grant a student access."""
    booklet = new_booklet(instructor_client)
    assert (
        post_booklet_staff(instructor_client, booklet["id"], assistant.id).status_code
        == 201
    )

    response = post_booklet_grant(assistant_client, booklet["id"], student.id)

    assert response.status_code == 201, response.text


def test_student_cannot_grant_booklet_access(
    instructor_client, student_client, student
):
    """BK-5: a student gets 403 when granting access."""
    booklet = new_booklet(instructor_client)

    response = post_booklet_grant(student_client, booklet["id"], student.id)

    assert response.status_code == 403


def test_revoked_access_stops_the_next_read_link(
    instructor_client, student_client, student
):
    """BK-5: after revoke, the student's next read-link request gets 403."""
    booklet, unit1, _ = booklet_with_two_units(instructor_client)
    new_booklet_grant(instructor_client, booklet["id"], student.id)
    assert new_read_link(student_client, booklet["id"], unit1["id"])

    revoked = post_booklet_revoke(instructor_client, booklet["id"], student.id)
    response = post_read_link(student_client, booklet["id"], unit1["id"])

    assert revoked.status_code == 204, revoked.text
    assert response.status_code == 403


# --- B3b.7 (API part): catalog and the student's list ---


def test_catalog_lists_only_published_booklets_without_file_keys(
    instructor_client, student_client, db_session
):
    """B3b.7: the catalog shows published booklets with unit titles and no file keys."""
    _, unit1, _ = booklet_with_two_units(instructor_client)
    new_booklet(instructor_client, title="Still a draft")
    key = booklet_unit_row(db_session, unit1["id"]).file_key

    response = get_catalog(student_client)

    assert response.status_code == 200, response.text
    items = response.json()
    assert [item["title"] for item in items] == ["Python Basics"]
    assert [unit["title"] for unit in items[0]["units"]] == ["Unit 1", "Unit 2"]
    assert "file_key" not in response.text
    assert key not in response.text


def test_my_booklets_lists_only_booklets_granted_to_me(
    instructor_client, student_client, student
):
    """B3b.7: a student's list shows the booklets granted to them, not the others."""
    granted = new_booklet(instructor_client, title="Granted to Sam")
    other = new_booklet(instructor_client, title="Not granted")
    new_booklet_grant(instructor_client, granted["id"], student.id)

    response = get_my_booklets(student_client)

    assert response.status_code == 200, response.text
    ids = [item["id"] for item in response.json()]
    assert granted["id"] in ids
    assert other["id"] not in ids


# --- staff list: the booklets a manager can work on, drafts included ---


def test_mine_lists_own_and_assigned_booklets_including_drafts(
    instructor_client, assistant_client, assistant, other_instructor_client
):
    """Managers see their own drafts and booklets they were assigned to, not other teachers' booklets."""
    own = new_booklet(instructor_client, title="My draft")
    assigned = new_booklet(other_instructor_client, title="Assigned to me")
    hidden = new_booklet(other_instructor_client, title="Not mine")
    assert (
        post_booklet_staff(
            other_instructor_client, assigned["id"], assistant.id
        ).status_code
        == 201
    )

    mine = instructor_client.get("/booklets/mine")
    assistant_list = assistant_client.get("/booklets/mine")

    assert mine.status_code == 200, mine.text
    assert [item["id"] for item in mine.json()] == [own["id"]]
    assert hidden["id"] not in [item["id"] for item in assistant_list.json()]
    assert assigned["id"] in [item["id"] for item in assistant_list.json()]


def test_mine_is_refused_for_students(student_client):
    """A student gets 403 from the staff list."""
    assert student_client.get("/booklets/mine").status_code == 403
