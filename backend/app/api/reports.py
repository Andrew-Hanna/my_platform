"""Instructor reports: completion summary and the learner progress CSV download."""

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session as DbSession

from app.deps import csrf_protect, get_db, require_role
from app.errors import DomainError
from app.models import Course, User
from app.services import reports as reports_svc
from app.services.courses import can_manage

router = APIRouter(dependencies=[Depends(csrf_protect)])
AUTHORS = require_role("instructor", "assistant", "admin")


def _managed_course(db: DbSession, user: User, course_id: int) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        raise DomainError(404, "Course not found")
    if not can_manage(db, user, course):
        raise DomainError(403, "You do not have permission to do this")
    return course


@router.get("/courses/{course_id}/reports/summary")
def summary(
    course_id: int,
    user: User = Depends(AUTHORS),
    db: DbSession = Depends(get_db),
) -> dict:
    course = _managed_course(db, user, course_id)
    return reports_svc.summary(db, course)


@router.get("/courses/{course_id}/reports/progress.csv")
def progress_csv(
    course_id: int,
    user: User = Depends(AUTHORS),
    db: DbSession = Depends(get_db),
) -> Response:
    course: Course = _managed_course(db, user, course_id)
    body = reports_svc.progress_csv(db, course)
    return Response(
        content=body,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="course-{course.id}-progress.csv"'
        },
    )
