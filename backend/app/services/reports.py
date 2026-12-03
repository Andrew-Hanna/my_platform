"""Course reports for instructors: completion summary and the learner progress CSV. No HTTP code here."""

import csv
import io

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.models import Course, Enrollment, User
from app.services.progress import progress_summary

CSV_HEADER = [
    "learner_name",
    "email",
    "status",
    "enrolled_at",
    "progress_percent",
    "is_complete",
]
FORMULA_START = ("=", "+", "-", "@")


def _enrollments(db: DbSession, course: Course) -> list[tuple[Enrollment, User]]:
    rows = db.execute(
        select(Enrollment, User)
        .join(User, User.id == Enrollment.user_id)
        .where(Enrollment.course_id == course.id)
        .order_by(Enrollment.enrolled_at, Enrollment.id)
    ).all()
    return [(e, u) for e, u in rows]


def summary(db: DbSession, course: Course) -> dict:
    """Active enrollments, how many of them are complete, and the completion rate."""
    active = [(e, u) for e, u in _enrollments(db, course) if e.status == "active"]
    completed = sum(1 for e, _ in active if progress_summary(db, e)["is_complete"])
    rate = round(completed * 100 / len(active), 1) if active else 0.0
    return {
        "active_enrollments": len(active),
        "completed_enrollments": completed,
        "completion_rate_percent": rate,
    }


def _safe(cell: str) -> str:
    """Stop spreadsheet formula injection: a leading =, +, -, or @ gets an apostrophe in front."""
    return "'" + cell if cell.startswith(FORMULA_START) else cell


def progress_csv(db: DbSession, course: Course) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for enrollment, user in _enrollments(db, course):
        info = progress_summary(db, enrollment)
        writer.writerow(
            [
                _safe(user.name),
                _safe(user.email),
                enrollment.status,
                enrollment.enrolled_at.date().isoformat(),
                info["progress_percent"],
                "yes" if info["is_complete"] else "no",
            ]
        )
    return out.getvalue()
