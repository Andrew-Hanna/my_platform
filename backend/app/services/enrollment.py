"""Enrolling and dropping courses, and the check that a learner may see a course's lessons. No HTTP code here."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.errors import DomainError
from app.models import Course, Enrollment, User
from app.services.courses import can_manage

NOT_ENROLLED_MESSAGE = "Enroll in this course to see its lessons"


def now() -> datetime:
    return datetime.now(UTC)


def active_enrollment(db: DbSession, user_id: int, course_id: int) -> Enrollment | None:
    """The learner's active enrollment in a course, or None."""
    return db.scalar(
        select(Enrollment).where(
            Enrollment.user_id == user_id,
            Enrollment.course_id == course_id,
            Enrollment.status == "active",
        )
    )


def enroll(db: DbSession, user: User, course: Course) -> Enrollment:
    """Enroll a learner in a published course. Enrolling again while active is refused."""
    if user.role != "student":
        raise DomainError(403, "Only learners can enroll")
    if course.status != "published":
        raise DomainError(404, "Course not found")
    row = db.scalar(
        select(Enrollment).where(
            Enrollment.user_id == user.id, Enrollment.course_id == course.id
        )
    )
    if row is not None and row.status == "active":
        raise DomainError(409, "Already enrolled")
    if row is None:
        row = Enrollment(
            user_id=user.id, course_id=course.id, status="active", enrolled_at=now()
        )
        db.add(row)
    else:
        row.status = "active"
    db.commit()
    return row


def drop(db: DbSession, user: User, course_id: int) -> None:
    """Mark the learner's enrollment as dropped. Progress is kept for a later re-enroll."""
    row = active_enrollment(db, user.id, course_id)
    if row is None:
        raise DomainError(404, "You are not enrolled in this course")
    row.status = "dropped"
    db.commit()


def require_learning_access(db: DbSession, user: User, course: Course) -> bool:
    """Returns True for managers, True for active learners, and raises otherwise.

    Learners who are not enrolled get 403; unpublished courses are hidden (404) from everyone but managers.
    """
    if can_manage(db, user, course):
        return True
    if course.status != "published":
        raise DomainError(404, "Course not found")
    if active_enrollment(db, user.id, course.id):
        return False
    raise DomainError(403, NOT_ENROLLED_MESSAGE)
