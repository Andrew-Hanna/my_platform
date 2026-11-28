"""Booklets: create, units, PDF upload, access grants, the catalog, and short-lived read links."""

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy.orm import Session as DbSession

from app.adapters.storage import FileStorage, get_file_storage
from app.deps import csrf_protect, current_user, get_db, require_role
from app.errors import DomainError
from app.models import Booklet, User
from app.schemas import BookletGrantIn, BookletIn, BookletStaffIn, BookletUnitIn
from app.services import booklets as svc

router = APIRouter(dependencies=[Depends(csrf_protect)])
MANAGERS = ("instructor", "assistant", "admin")


def _booklet_or_404(db: DbSession, booklet_id: int) -> Booklet:
    booklet = db.get(Booklet, booklet_id)
    if booklet is None:
        raise DomainError(404, "Booklet not found")
    return booklet


@router.post("/booklets", status_code=201)
def create_booklet(
    body: BookletIn,
    user: User = Depends(require_role("instructor", "admin")),
    db: DbSession = Depends(get_db),
) -> dict:
    booklet = svc.create_booklet(db, user, body.title, body.description)
    return svc.booklet_json(db, booklet)


@router.get("/booklets")
def catalog(
    db: DbSession = Depends(get_db),
) -> list[dict]:
    """Published booklets only, with unit titles. File keys are never included."""
    return [svc.catalog_json(db, booklet) for booklet in svc.published_booklets(db)]


@router.get("/booklets/mine")
def mine(
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> list[dict]:
    """Booklets this person can manage (drafts included): their own, assigned to them, or all for admins."""
    return [
        {"id": booklet.id, "title": booklet.title, "status": booklet.status}
        for booklet in svc.manageable_booklets(db, user)
    ]


@router.get("/booklets/{booklet_id}")
def get_booklet(
    booklet_id: int,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    booklet = svc.booklet_for_manage(db, user, booklet_id)
    return svc.booklet_json(db, booklet)


@router.post("/booklets/{booklet_id}/publish")
def publish(
    booklet_id: int,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    booklet = svc.booklet_for_manage(db, user, booklet_id)
    svc.publish_booklet(db, booklet)
    return svc.booklet_json(db, booklet)


@router.post("/booklets/{booklet_id}/units", status_code=201)
def add_unit(
    booklet_id: int,
    body: BookletUnitIn,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    booklet = svc.booklet_for_manage(db, user, booklet_id)
    unit = svc.add_unit(db, booklet, body.title, body.position)
    return svc.unit_json(unit)


@router.post("/booklets/{booklet_id}/units/{unit_id}/file")
def upload_unit_file(
    booklet_id: int,
    unit_id: int,
    file: UploadFile = File(...),
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_file_storage),
) -> dict:
    """Upload one PDF for a unit. Only PDFs up to the configured size are kept."""
    data = file.file.read()
    unit = svc.upload_unit_file(
        db, storage, user, booklet_id, unit_id, data, file.content_type
    )
    return svc.unit_json(unit)


@router.post("/booklets/{booklet_id}/staff", status_code=201)
def add_staff(
    booklet_id: int,
    body: BookletStaffIn,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    booklet = svc.booklet_for_manage(db, user, booklet_id)
    svc.add_staff(db, booklet, body.user_id)
    return {"booklet_id": booklet.id, "user_id": body.user_id}


@router.post("/booklets/{booklet_id}/access", status_code=201)
def grant(
    booklet_id: int,
    body: BookletGrantIn,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    booklet = svc.booklet_for_manage(db, user, booklet_id)
    grant_row = svc.grant_access(db, user, booklet, body.user_id, body.reason)
    return {
        "id": grant_row.id,
        "booklet_id": booklet.id,
        "user_id": grant_row.user_id,
        "reason": grant_row.reason,
    }


@router.post("/booklets/{booklet_id}/access/{student_id}/revoke", status_code=204)
def revoke(
    booklet_id: int,
    student_id: int,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> Response:
    booklet = svc.booklet_for_manage(db, user, booklet_id)
    svc.revoke_access(db, booklet, student_id)
    return Response(status_code=204)


@router.post("/booklets/{booklet_id}/units/{unit_id}/read-link")
def read_link(
    booklet_id: int,
    unit_id: int,
    user: User = Depends(current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    """A link that opens one unit's PDF for five minutes. Only for people with access."""
    return svc.read_link(db, user, booklet_id, unit_id)


@router.get("/booklets/{booklet_id}/units/{unit_id}/view/{token}")
def view_unit(
    booklet_id: int,
    unit_id: int,
    token: str,
    user: User = Depends(current_user),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_file_storage),
) -> Response:
    """The PDF itself, shown inline and never cached."""
    data = svc.read_unit_bytes(db, storage, user, booklet_id, unit_id, token)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="unit.pdf"',
            "Cache-Control": "no-store, private",
        },
    )


@router.get("/me/booklets")
def my_booklets(
    user: User = Depends(current_user),
    db: DbSession = Depends(get_db),
) -> list[dict]:
    return [
        {"id": booklet.id, "title": booklet.title, "description": booklet.description}
        for booklet in svc.granted_booklets(db, user)
    ]
