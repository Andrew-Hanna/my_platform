"""Course reports for instructors: completion summary and the learner progress CSV. No HTTP code here."""

import csv
import io
from collections import Counter
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.errors import DomainError
from app.models import Course, Enrollment, User
from app.services.progress import progress_summary

UTF8_BOM = "\ufeff"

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


def check_range(start: date | None, end: date | None) -> None:
    if start and end and start > end:
        raise DomainError(422, "Start date must be on or before end date")


def _in_range(enrollment: Enrollment, start: date | None, end: date | None) -> bool:
    """True when the enrollment date falls within the inclusive range. No bound means open-ended."""
    day = enrollment.enrolled_at.date()
    return (start is None or day >= start) and (end is None or day <= end)


def _ranged(
    db: DbSession, course: Course, start: date | None, end: date | None
) -> list[tuple[Enrollment, User]]:
    return [(e, u) for e, u in _enrollments(db, course) if _in_range(e, start, end)]


def summary(
    db: DbSession,
    course: Course,
    start: date | None = None,
    end: date | None = None,
) -> dict:
    """Active enrollments in the range, how many are complete, the completion rate, and enrollments per day."""
    check_range(start, end)
    rows = _ranged(db, course, start, end)
    active = [(e, u) for e, u in rows if e.status == "active"]
    completed = sum(1 for e, _ in active if progress_summary(db, e)["is_complete"])
    rate = round(completed * 100 / len(active), 1) if active else 0.0
    per_day = Counter(e.enrolled_at.date() for e, _ in active)
    return {
        "active_enrollments": len(active),
        "completed_enrollments": completed,
        "completion_rate_percent": rate,
        "by_day": [
            {"date": day.isoformat(), "enrolled": count}
            for day, count in sorted(per_day.items())
        ],
    }


def _safe(cell: str) -> str:
    """Stop spreadsheet formula injection: a leading =, +, -, or @ gets an apostrophe in front."""
    return "'" + cell if cell.startswith(FORMULA_START) else cell


def progress_csv(
    db: DbSession,
    course: Course,
    start: date | None = None,
    end: date | None = None,
) -> str:
    """The learner progress CSV, with a UTF-8 byte order mark so Excel reads non-ASCII names correctly."""
    check_range(start, end)
    out = io.StringIO()
    out.write(UTF8_BOM)
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for enrollment, user in _ranged(db, course, start, end):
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
