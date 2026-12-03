"""Learner endpoints: enroll, drop, My courses, the course player, and lesson progress."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.deps import csrf_protect, get_db, require_role
from app.errors import DomainError
from app.models import Course, Enrollment, Lesson, Quiz, Section, User
from app.services import enrollment as enroll_svc
from app.services import progress as progress_svc
from app.services.courses import can_manage

router = APIRouter(dependencies=[Depends(csrf_protect)])
ANY_USER = require_role("student", "assistant", "instructor", "admin")


def _course_or_404(db: DbSession, course_id: int) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        raise DomainError(404, "Course not found")
    return course


def _lesson_and_course(db: DbSession, lesson_id: int) -> tuple[Lesson, Course]:
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise DomainError(404, "Lesson not found")
    section = db.get(Section, lesson.section_id)
    return lesson, db.get(Course, section.course_id)


def _enrollment_for(db: DbSession, user: User, course: Course):
    """The learner's enrollment, or None for managers (who view without enrolling)."""
    if enroll_svc.require_learning_access(db, user, course):
        return None
    return enroll_svc.active_enrollment(db, user.id, course.id)


@router.post("/courses/{course_id}/enroll", status_code=201)
def enroll(
    course_id: int,
    user: User = Depends(ANY_USER),
    db: DbSession = Depends(get_db),
) -> dict:
    course = _course_or_404(db, course_id)
    row = enroll_svc.enroll(db, user, course)
    return {"course_id": course.id, "status": row.status}


@router.delete("/courses/{course_id}/enroll", status_code=204)
def drop(
    course_id: int,
    user: User = Depends(ANY_USER),
    db: DbSession = Depends(get_db),
) -> Response:
    enroll_svc.drop(db, user, course_id)
    return Response(status_code=204)


@router.get("/my/courses")
def my_courses(user: User = Depends(ANY_USER), db: DbSession = Depends(get_db)) -> dict:
    rows = db.execute(
        select(Course)
        .join(Enrollment, Enrollment.course_id == Course.id)
        .where(
            Enrollment.user_id == user.id,
            Enrollment.status == "active",
            Course.status == "published",
        )
        .order_by(Course.title)
    ).scalars()
    courses = []
    for course in rows:
        row = enroll_svc.active_enrollment(db, user.id, course.id)
        info = progress_svc.progress_summary(db, row)
        courses.append(
            {
                "course_id": course.id,
                "title": course.title,
                "slug": course.slug,
                "status": "active",
                **info,
            }
        )
    return {"courses": courses}


@router.get("/courses/{course_id}/player")
def player(
    course_id: int,
    user: User = Depends(ANY_USER),
    db: DbSession = Depends(get_db),
) -> dict:
    course = _course_or_404(db, course_id)
    row = _enrollment_for(db, user, course)
    lessons = progress_svc.ordered_lessons(db, course.id)
    done = progress_svc.completed_lesson_ids(db, row) if row else set()
    sections: dict[int, dict] = {}
    for section, lesson in lessons:
        bucket = sections.setdefault(
            section.id, {"id": section.id, "title": section.title, "lessons": []}
        )
        bucket["lessons"].append(
            {
                "id": lesson.id,
                "title": lesson.title,
                "content_type": lesson.content_type,
                "is_required": lesson.is_required,
                "position": lesson.position,
                "completed": lesson.id in done,
            }
        )
    info = progress_svc.progress_summary(db, row) if row else None
    return {
        "course": {"id": course.id, "title": course.title, "slug": course.slug},
        "progress_percent": info["progress_percent"] if info else 0,
        "is_complete": info["is_complete"] if info else False,
        "next_lesson_id": info["next_lesson_id"] if info else None,
        "sections": list(sections.values()),
    }


def _lesson_body(db: DbSession, lesson: Lesson) -> tuple[str | None, int | None]:
    """Text, video URL, or file reference for the viewer. Quiz lessons have no body."""
    if lesson.content_type == "quiz":
        quiz = db.scalar(select(Quiz).where(Quiz.lesson_id == lesson.id))
        return None, quiz.id if quiz else None
    return lesson.body, None


@router.get("/lessons/{lesson_id}/view")
def view_lesson(
    lesson_id: int,
    user: User = Depends(ANY_USER),
    db: DbSession = Depends(get_db),
) -> dict:
    lesson, course = _lesson_and_course(db, lesson_id)
    row = _enrollment_for(db, user, course)
    lessons = [
        lesson_row for _, lesson_row in progress_svc.ordered_lessons(db, course.id)
    ]
    index = next(i for i, item in enumerate(lessons) if item.id == lesson.id)
    body, quiz_id = _lesson_body(db, lesson)
    done = progress_svc.completed_lesson_ids(db, row) if row else set()
    payload = {
        "id": lesson.id,
        "title": lesson.title,
        "content_type": lesson.content_type,
        "body": body,
        "is_required": lesson.is_required,
        "completed": lesson.id in done,
        "previous_lesson_id": lessons[index - 1].id if index > 0 else None,
        "next_lesson_id": lessons[index + 1].id if index + 1 < len(lessons) else None,
    }
    if lesson.content_type == "quiz":
        payload["quiz_id"] = quiz_id
    if row is not None:
        progress_svc.mark_viewed(db, row, lesson)
    return payload


@router.post("/lessons/{lesson_id}/view", status_code=204)
def record_view(
    lesson_id: int,
    user: User = Depends(ANY_USER),
    db: DbSession = Depends(get_db),
) -> Response:
    lesson, course = _lesson_and_course(db, lesson_id)
    row = _enrollment_for(db, user, course)
    if row is None:
        return Response(status_code=204)
    progress_svc.mark_viewed(db, row, lesson)
    return Response(status_code=204)


@router.post("/lessons/{lesson_id}/complete")
def complete_lesson(
    lesson_id: int,
    user: User = Depends(ANY_USER),
    db: DbSession = Depends(get_db),
) -> dict:
    lesson, course = _lesson_and_course(db, lesson_id)
    if user.role != "student" or can_manage(db, user, course):
        raise DomainError(403, "Only learners can complete lessons")
    row = enroll_svc.active_enrollment(db, user.id, course.id)
    if row is None:
        raise DomainError(403, enroll_svc.NOT_ENROLLED_MESSAGE)
    progress_svc.mark_complete(db, row, lesson)
    info = progress_svc.progress_summary(db, row)
    return {
        "lesson_id": lesson.id,
        "completed": True,
        "progress_percent": info["progress_percent"],
        "is_complete": info["is_complete"],
    }
