"""Helpers for the Phase 3b tests (booklets: units, PDF uploads, access, viewer links).

The app code for booklets does not exist yet, so this file records the contract the tests assume:

  POST /booklets                                   create (instructor, admin) -> 201, booklet JSON
  GET  /booklets/{id}                              staff view -> 200, "units" in position order
  POST /booklets/{id}/publish                      -> 200, status "published"
  GET  /booklets                                   catalog, published only -> 200 list with unit titles
  POST /booklets/{id}/units                        {title, position} -> 201, unit JSON
  POST /booklets/{id}/units/{unit_id}/file         multipart field "file" -> 200
  POST /booklets/{id}/staff                        {user_id}, assign an assistant -> 201
  POST /booklets/{id}/access                       {user_id, reason} grant -> 201
  POST /booklets/{id}/access/{student_id}/revoke   -> 204
  POST /booklets/{id}/units/{unit_id}/read-link    -> 200 {"url": ..., "expires_in": 300}
  GET  <url from read-link>                        -> 200, application/pdf, Content-Disposition inline
  GET  /me/booklets                                booklets granted to the caller -> 200 list
  Clock: app.services.booklets.now() gives the time used for link expiry (tests replace it).
  Size limit: setting booklet_max_bytes (environment variable BOOKLET_MAX_BYTES).
  Storage: app.adapters.storage.get_file_storage (tests override it with a tmp_path folder).

Helpers named new_* assert success and return the JSON.
Helpers named post_*, get_*, and so on return the raw response, so a test can check a failure status.
App code is imported only inside the functions that need it.
"""

from tests.helpers import csrf_headers, post_with_csrf

SMALL_LIMIT = 1024
LINK_SECONDS = 300


def pdf_bytes(label="unit"):
    """Bytes that start with the PDF signature, with a label so each unit's file differs."""
    return b"%PDF-1.4\n" + label.encode() + b"\n" + b"0" * 120


def post_booklet(client, **overrides):
    """POST a booklet with a valid body. Keyword arguments replace fields. Returns the raw response."""
    body = {"title": "Python Basics", "description": "Study notes for month one."}
    body.update(overrides)
    return post_with_csrf(client, "/booklets", json=body)


def new_booklet(client, **overrides):
    """Create a booklet and return its JSON. The test fails if the create does not return 201."""
    response = post_booklet(client, **overrides)
    assert response.status_code == 201, response.text
    return response.json()


def get_booklet(client, booklet_id):
    """GET one booklet (staff view, with units). Returns the raw response."""
    return client.get(f"/booklets/{booklet_id}")


def publish_booklet(client, booklet_id):
    """Publish a booklet so it appears in the catalog. Returns the raw response."""
    return post_with_csrf(client, f"/booklets/{booklet_id}/publish")


def post_unit(client, booklet_id, title="Unit 1", position=1):
    """Add a unit to a booklet. Returns the raw response."""
    return post_with_csrf(
        client,
        f"/booklets/{booklet_id}/units",
        json={"title": title, "position": position},
    )


def new_unit(client, booklet_id, title="Unit 1", position=1):
    """Add a unit and return its JSON. The test fails if the create does not return 201."""
    response = post_unit(client, booklet_id, title, position)
    assert response.status_code == 201, response.text
    return response.json()


def post_unit_file(
    client, booklet_id, unit_id, data=None, content_type="application/pdf"
):
    """Upload a file for one unit as multipart field "file". Returns the raw response."""
    if data is None:
        data = pdf_bytes()
    return client.post(
        f"/booklets/{booklet_id}/units/{unit_id}/file",
        files={"file": ("unit.pdf", data, content_type)},
        headers=csrf_headers(client),
    )


def new_unit_file(client, booklet_id, unit_id, data=None):
    """Upload a unit file. The test fails if the upload does not return 200."""
    response = post_unit_file(client, booklet_id, unit_id, data)
    assert response.status_code == 200, response.text
    return response


def booklet_with_two_units(instructor_client):
    """A published booklet with Unit 1 and Unit 2, each with its own PDF. Returns (booklet, unit1, unit2)."""
    booklet = new_booklet(instructor_client)
    unit1 = new_unit(instructor_client, booklet["id"], title="Unit 1", position=1)
    unit2 = new_unit(instructor_client, booklet["id"], title="Unit 2", position=2)
    new_unit_file(instructor_client, booklet["id"], unit1["id"], pdf_bytes("one"))
    new_unit_file(instructor_client, booklet["id"], unit2["id"], pdf_bytes("two"))
    response = publish_booklet(instructor_client, booklet["id"])
    assert response.status_code == 200, response.text
    return booklet, unit1, unit2


def post_booklet_staff(client, booklet_id, user_id):
    """Assign an assistant to one booklet. Returns the raw response."""
    return post_with_csrf(
        client, f"/booklets/{booklet_id}/staff", json={"user_id": user_id}
    )


def post_booklet_grant(client, booklet_id, user_id, reason="manual"):
    """Give one student access to one booklet. Returns the raw response."""
    return post_with_csrf(
        client,
        f"/booklets/{booklet_id}/access",
        json={"user_id": user_id, "reason": reason},
    )


def new_booklet_grant(client, booklet_id, user_id, reason="manual"):
    """Grant booklet access. The test fails if the grant does not return 201."""
    response = post_booklet_grant(client, booklet_id, user_id, reason)
    assert response.status_code == 201, response.text
    return response.json()


def post_booklet_revoke(client, booklet_id, user_id):
    """Take a student's booklet access away. Returns the raw response."""
    return post_with_csrf(client, f"/booklets/{booklet_id}/access/{user_id}/revoke")


def post_read_link(client, booklet_id, unit_id):
    """Ask for a short-lived viewer link for one unit. Returns the raw response."""
    return post_with_csrf(client, f"/booklets/{booklet_id}/units/{unit_id}/read-link")


def new_read_link(client, booklet_id, unit_id):
    """Ask for a viewer link and return its JSON. The test fails if the request is not 200."""
    response = post_read_link(client, booklet_id, unit_id)
    assert response.status_code == 200, response.text
    return response.json()


def get_catalog(client):
    """GET the booklet catalog (published booklets only). Returns the raw response."""
    return client.get("/booklets")


def get_my_booklets(client):
    """GET the booklets granted to the caller. Returns the raw response."""
    return client.get("/me/booklets")


def swap_unit_in_link(url, from_unit_id, to_unit_id):
    """Change the unit segment of a viewer link to another unit, keeping the same token."""
    segment = f"/units/{from_unit_id}/"
    assert segment in url, f"unit segment not found in link: {url}"
    return url.replace(segment, f"/units/{to_unit_id}/")


def booklet_unit_row(db_session, unit_id):
    """Load one BookletUnit row with the latest committed data."""
    from app.models import BookletUnit

    db_session.expire_all()
    return db_session.get(BookletUnit, unit_id)


def set_booklet_clock(monkeypatch, seconds_ahead):
    """Move the booklet clock forward so links issued now look expired after the given seconds."""
    from datetime import timedelta

    from tests.helpers import utc_now

    monkeypatch.setattr(
        "app.services.booklets.now",
        lambda: utc_now() + timedelta(seconds=seconds_ahead),
    )
