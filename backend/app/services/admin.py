"""Admin rules: user list and search, role changes with an audit row, platform settings, and totals. No HTTP code here."""

from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session as DbSession

from app.errors import DomainError
from app.models import AuditLog, Course, Enrollment, PlatformSetting, User

ROLES = ("student", "assistant", "instructor", "admin")
RECORDING_KEY = "recording_access_days"
INVITE_KEY = "invite_days"
DEFAULTS = {RECORDING_KEY: 7, INVITE_KEY: 3}
BOUNDS = {RECORDING_KEY: (1, 365), INVITE_KEY: (1, 30)}


def now() -> datetime:
    return datetime.now(UTC)


def audit(
    db: DbSession, actor: User, action: str, target_type: str, target_id, meta: dict
) -> None:
    db.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            meta=meta,
            created_at=now(),
        )
    )


def list_users(
    db: DbSession, q: str | None, role: str | None, page: int, page_size: int
) -> dict:
    """One page of users, newest first, optionally filtered by name or email text and by role."""
    stmt = select(User)
    if q:
        pattern = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(User.name).like(pattern),
                func.lower(User.email).like(pattern),
            )
        )
    if role:
        stmt = stmt.where(User.role == role)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(
        stmt.order_by(User.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [
            {
                "id": u.id,
                "name": u.name,
                "email": u.email,
                "role": u.role,
                "status": u.status,
                "created_at": u.created_at.isoformat(),
            }
            for u in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def change_role(db: DbSession, actor: User, user_id: int, role: str) -> User:
    if role not in ROLES:
        raise DomainError(422, "Role must be student, assistant, instructor, or admin")
    if user_id == actor.id:
        raise DomainError(409, "You cannot change your own role")
    user = db.get(User, user_id)
    if user is None:
        raise DomainError(404, "User not found")
    old = user.role
    user.role = role
    audit(db, actor, "user.role_changed", "user", user.id, {"from": old, "to": role})
    db.commit()
    return user


def _setting_value(db: DbSession, key: str) -> int:
    row = db.get(PlatformSetting, key)
    if row is None:
        return DEFAULTS[key]
    try:
        return int(row.value)
    except ValueError:
        return DEFAULTS[key]


def get_settings(db: DbSession) -> dict:
    return {
        RECORDING_KEY: _setting_value(db, RECORDING_KEY),
        INVITE_KEY: _setting_value(db, INVITE_KEY),
    }


def update_settings(db: DbSession, actor: User, values: dict) -> dict:
    for key, (low, high) in BOUNDS.items():
        number = values[key]
        if not isinstance(number, int) or not low <= number <= high:
            raise DomainError(422, f"{key} must be between {low} and {high}")
    for key in BOUNDS:
        row = db.get(PlatformSetting, key)
        if row is None:
            db.add(PlatformSetting(key=key, value=str(values[key])))
        else:
            row.value = str(values[key])
    audit(db, actor, "settings.updated", "settings", "platform", dict(values))
    db.commit()
    return get_settings(db)


def overview(db: DbSession) -> dict:
    return {
        "users": db.scalar(select(func.count(User.id))),
        "courses": db.scalar(select(func.count(Course.id))),
        "published_courses": db.scalar(
            select(func.count(Course.id)).where(Course.status == "published")
        ),
        "active_enrollments": db.scalar(
            select(func.count(Enrollment.id)).where(Enrollment.status == "active")
        ),
    }


def list_courses(db: DbSession) -> list[dict]:
    """Every course, drafts included, for the admin courses screen."""
    rows = db.execute(
        select(Course, User.name)
        .join(User, User.id == Course.instructor_id)
        .order_by(Course.title)
    ).all()
    return [
        {
            "id": course.id,
            "title": course.title,
            "slug": course.slug,
            "status": course.status,
            "category_id": course.category_id,
            "access_days": course.access_days,
            "instructor_name": name,
        }
        for course, name in rows
    ]


def list_audit(db: DbSession, page: int, page_size: int) -> dict:
    """One page of admin actions, newest first, with the name of the admin who made each change."""
    total = db.scalar(select(func.count()).select_from(AuditLog))
    rows = db.execute(
        select(AuditLog, User.name)
        .join(User, User.id == AuditLog.actor_id)
        .order_by(AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [
            {
                "id": entry.id,
                "actor_name": actor_name,
                "action": entry.action,
                "target_type": entry.target_type,
                "target_id": entry.target_id,
                "meta": entry.meta,
                "created_at": entry.created_at.isoformat(),
            }
            for entry, actor_name in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
