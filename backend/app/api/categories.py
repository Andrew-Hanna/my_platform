"""Course categories: anyone can read them; only admins change them."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session as DbSession

from app.deps import csrf_protect, get_db, require_role
from app.errors import DomainError
from app.models import Category, Course, User
from app.schemas import CategoryIn, CategoryRename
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


@router.patch("/{category_id}")
def rename_category(
    category_id: int,
    body: CategoryRename,
    admin: User = Depends(require_role("admin")),
    db: DbSession = Depends(get_db),
) -> dict:
    """Rename a category. The slug follows the name."""
    category = db.get(Category, category_id)
    if category is None:
        raise DomainError(404, "Category not found")
    name = body.name.strip()
    if not name:
        raise DomainError(422, "Name is required")
    clash = db.scalar(
        select(Category.id).where(Category.name == name, Category.id != category_id)
    )
    if clash is not None:
        raise DomainError(409, "A category with this name already exists")
    category.name = name
    category.slug = slugify(name, "category")
    db.commit()
    return _json(category)


@router.delete("/{category_id}", status_code=204)
def delete_category(
    category_id: int,
    move_to: int | None = Query(default=None),
    admin: User = Depends(require_role("admin")),
    db: DbSession = Depends(get_db),
) -> Response:
    """Remove a category. Courses still in it must be moved first, with move_to."""
    category = db.get(Category, category_id)
    if category is None:
        raise DomainError(404, "Category not found")
    in_use = db.scalar(
        select(func.count(Course.id)).where(Course.category_id == category_id)
    )
    if in_use:
        if move_to is None:
            raise DomainError(
                409, "Reassign the courses in this category first, then delete it"
            )
        if move_to == category_id:
            raise DomainError(422, "Choose a different category")
        target = db.get(Category, move_to)
        if target is None:
            raise DomainError(404, "Target category not found")
        db.execute(
            update(Course)
            .where(Course.category_id == category_id)
            .values(category_id=move_to)
        )
    db.delete(category)
    db.commit()
    return Response(status_code=204)
