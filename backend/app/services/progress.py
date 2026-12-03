"""Progress rules: which lessons count as done, the percent, course completion, and the next lesson."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.errors import DomainError
from app.models import (
    Enrollment,
    Lesson,
    LessonProgress,
    Quiz,
    QuizAttempt,
    Section,
)
from app.services.quizzes import SUBMITTED, result_json


def now() -> datetime:
    return datetime.now(UTC)


def ordered_lessons(db: DbSession, course_id: int) -> list[tuple[Section, Lesson]]:
    """Every lesson in the course, in reading order: section position, then lesson position."""
    rows = db.execute(
        select(Section, Lesson)
        .join(Lesson, Lesson.section_id == Section.id)
        .where(Section.course_id == course_id)
        .order_by(Section.position, Section.id, Lesson.position, Lesson.id)
    ).all()
    return [(section, lesson) for section, lesson in rows]


def quiz_passed(db: DbSession, user_id: int, lesson_id: int) -> bool:
    """True when the learner has a submitted attempt at this quiz whose result is passed."""
    quiz = db.scalar(select(Quiz).where(Quiz.lesson_id == lesson_id))
    if quiz is None:
        return False
    attempts = db.scalars(
        select(QuizAttempt).where(
            QuizAttempt.quiz_id == quiz.id,
            QuizAttempt.user_id == user_id,
            QuizAttempt.status == SUBMITTED,
        )
    ).all()
    return any(result_json(db, a)["result"] == "passed" for a in attempts)


def completed_lesson_ids(db: DbSession, enrollment: Enrollment) -> set[int]:
    """Lessons the learner has completed. Quiz lessons count only when passed."""
    rows = db.scalars(
        select(LessonProgress.lesson_id).where(
            LessonProgress.enrollment_id == enrollment.id,
            LessonProgress.completed_at.is_not(None),
        )
    ).all()
    done = set(rows)
    for _, lesson in ordered_lessons(db, enrollment.course_id):
        if lesson.content_type == "quiz" and quiz_passed(
            db, enrollment.user_id, lesson.id
        ):
            done.add(lesson.id)
    return done


def progress_summary(db: DbSession, enrollment: Enrollment) -> dict:
    """Percent, counts, completion flag, and the next lesson to open."""
    lessons = ordered_lessons(db, enrollment.course_id)
    done = completed_lesson_ids(db, enrollment)
    required = [lesson for _, lesson in lessons if lesson.is_required]
    completed_required = sum(1 for lesson in required if lesson.id in done)
    total_required = len(required)
    percent = round(completed_required * 100 / total_required) if total_required else 0
    next_id = None
    for lesson in required:
        if lesson.id not in done:
            next_id = lesson.id
            break
    if next_id is None:
        for _, lesson in lessons:
            if lesson.id not in done:
                next_id = lesson.id
                break
    return {
        "progress_percent": percent,
        "completed_required": completed_required,
        "total_required": total_required,
        "is_complete": total_required > 0 and completed_required == total_required,
        "next_lesson_id": next_id,
    }


def mark_complete(
    db: DbSession, enrollment: Enrollment, lesson: Lesson
) -> LessonProgress:
    """Record that the learner finished a lesson. Quiz lessons must be passed instead."""
    if lesson.content_type == "quiz" and not quiz_passed(
        db, enrollment.user_id, lesson.id
    ):
        raise DomainError(409, "Pass the quiz to complete this lesson")
    row = _progress_row(db, enrollment, lesson)
    if row.completed_at is None:
        row.completed_at = now()
    db.commit()
    return row


def mark_viewed(db: DbSession, enrollment: Enrollment, lesson: Lesson) -> None:
    row = _progress_row(db, enrollment, lesson)
    row.last_viewed_at = now()
    db.commit()


def _progress_row(
    db: DbSession, enrollment: Enrollment, lesson: Lesson
) -> LessonProgress:
    row = db.scalar(
        select(LessonProgress).where(
            LessonProgress.enrollment_id == enrollment.id,
            LessonProgress.lesson_id == lesson.id,
        )
    )
    if row is None:
        row = LessonProgress(enrollment_id=enrollment.id, lesson_id=lesson.id)
        db.add(row)
    return row
