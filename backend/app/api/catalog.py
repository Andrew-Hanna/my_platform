"""Public catalog: browse published courses, read a course page, and fetch cover images."""

import re

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session as DbSession

from app.adapters.storage import FileStorage, get_file_storage
from app.deps import get_db, optional_user
from app.errors import DomainError
from app.models import Course, User
from app.models import User as Instructor
from app.services import courses as svc

router = APIRouter()
COVER_NAME = re.compile(r"^[a-f0-9]{32}\.(png|jpg)$")


@router.get("/catalog")
def browse_catalog(
    q: str | None = None,
    category_id: int | None = None,
    db: DbSession = Depends(get_db),
) -> list[dict]:
    """Published courses, optionally filtered by a search word or a category."""
    return svc.catalog_items(db, q, category_id)


@router.get("/catalog/{slug}")
def course_page(
    slug: str,
    viewer: User | None = Depends(optional_user),
    db: DbSession = Depends(get_db),
) -> dict:
    """A course page with section and lesson titles. Lesson content is never included."""
    course = db.query(Course).filter(Course.slug == slug).one_or_none()
    if course is None:
        raise DomainError(404, "Course not found")
    visible = course.status == "published" or (
        viewer is not None and svc.can_manage(db, viewer, course)
    )
    if not visible:
        raise DomainError(404, "Course not found")
    data = svc.course_json(course)
    instructor = db.get(Instructor, course.instructor_id)
    data["instructor_name"] = instructor.name if instructor else None
    data["sections"] = svc.published_only_view(svc.sections_of(db, course), db)
    return data


@router.get("/media/covers/{filename}")
def get_cover(
    filename: str, storage: FileStorage = Depends(get_file_storage)
) -> Response:
    """Serve a cover image. Only names made by the upload code are accepted."""
    if not COVER_NAME.match(filename):
        raise DomainError(404, "Not found")
    try:
        data = storage.read(f"covers/{filename}")
    except FileNotFoundError as error:
        raise DomainError(404, "Not found") from error
    media_type = "image/png" if filename.endswith(".png") else "image/jpeg"
    return Response(content=data, media_type=media_type)
