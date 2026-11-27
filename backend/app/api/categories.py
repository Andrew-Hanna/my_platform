"""Course categories: anyone can read them; only admins change them."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.deps import csrf_protect, get_db, require_role
from app.errors import DomainError
from app.models import Category, Course, User
from app.schemas import CategoryIn
from app.services.auth import now
from app.services.courses import slugify

router = APIRouter(prefix="/categories", dependencies=[Depends(csrf_protect)])


def _json(category: Category) -> dict:
    return {"id": category.id, "name": category.name, "slug": category.slug}


@router.get("")
def list_categories(db: DbSession = Depends(get_db)) -> list[dict]:
    """All categories, alphabetical."""
    rows = db.scalars(select(Category).order_by(Category.name)).all()
    return [_json(row) for row in rows]


@router.post("", status_code=201)
def create_category(
    body: CategoryIn,
    admin: User = Depends(require_role("admin")),
    db: DbSession = Depends(get_db),
) -> dict:
    """Add a category. Names must be unique."""
    name = body.name.strip()
    if not name:
        raise DomainError(422, "Name is required")
    if db.scalar(select(Category.id).where(Category.name == name)) is not None:
        raise DomainError(409, "A category with this name already exists")
    category = Category(name=name, slug=slugify(name, "category"), created_at=now())
    db.add(category)
    db.commit()
    return _json(category)


@router.delete("/{category_id}", status_code=204)
def delete_category(
    category_id: int,
    admin: User = Depends(require_role("admin")),
    db: DbSession = Depends(get_db),
) -> Response:
    """Remove a category that no course uses."""
    category = db.get(Category, category_id)
    if category is None:
        raise DomainError(404, "Category not found")
    in_use = db.scalar(
        select(func.count(Course.id)).where(Course.category_id == category_id)
    )
    if in_use:
        raise DomainError(
            409, "Reassign the courses in this category first, then delete it"
        )
    db.delete(category)
    db.commit()
    return Response(status_code=204)
