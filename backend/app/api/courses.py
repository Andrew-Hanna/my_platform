"""Course authoring: courses, assistants, sections, lessons, publishing, and cover images."""

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.adapters.storage import FileStorage, get_file_storage
from app.deps import csrf_protect, get_db, optional_user, require_role
from app.errors import DomainError
from app.models import Course, Lesson, Section, User
from app.schemas import (
    CourseIn,
    CoursePatch,
    LessonIn,
    LessonPatch,
    OrderIn,
    SectionIn,
    StaffIn,
)
from app.services import courses as svc

router = APIRouter(dependencies=[Depends(csrf_protect)])
AUTHORS = ("instructor", "assistant", "admin")


def _lesson_json(lesson: Lesson) -> dict:
    return {
        "id": lesson.id,
        "section_id": lesson.section_id,
        "title": lesson.title,
        "content_type": lesson.content_type,
        "body": lesson.body,
        "position": lesson.position,
        "is_required": lesson.is_required,
    }


def _section_json(db: DbSession, section: Section) -> dict:
    lessons = db.scalars(
        select(Lesson).where(Lesson.section_id == section.id).order_by(Lesson.position)
    ).all()
    return {
        "id": section.id,
        "title": section.title,
        "position": section.position,
        "lessons": [_lesson_json(lesson) for lesson in lessons],
    }


# Fixed paths are declared before /courses/{course_id} so "mine" is not read as an id.
@router.get("/courses/mine")
def my_courses(
    user: User = Depends(require_role(*AUTHORS)), db: DbSession = Depends(get_db)
) -> list[dict]:
    """Courses the caller teaches or helps with. Admins see every course."""
    query = select(Course).order_by(Course.created_at.desc())
    if user.role != "admin":
        query = query.where(
            (Course.instructor_id == user.id)
            | (
                Course.id.in_(
                    select(svc.CourseStaff.course_id).where(
                        svc.CourseStaff.user_id == user.id
                    )
                )
            )
        )
    return [svc.course_json(row) for row in db.scalars(query).all()]


@router.post("/courses", status_code=201)
def create_course(
    body: CourseIn,
    user: User = Depends(require_role("instructor", "admin")),
    db: DbSession = Depends(get_db),
) -> dict:
    """Start a new draft course owned by the caller."""
    course = svc.create_course(
        db,
        user,
        body.title,
        body.short_description,
        body.description,
        body.category_id,
        body.level,
    )
    return svc.course_json(course)


@router.get("/courses/{course_id}")
def get_course(
    course_id: int,
    viewer: User | None = Depends(optional_user),
    db: DbSession = Depends(get_db),
) -> dict:
    """Editors see the full course with lesson content. Everyone else sees published courses only."""
    course = db.get(Course, course_id)
    if course is None:
        raise DomainError(404, "Course not found")
    if viewer is not None and svc.can_manage(db, viewer, course):
        data = svc.course_json(course)
        data["sections"] = [_section_json(db, s) for s in svc.sections_of(db, course)]
        return data
    if course.status != "published":
        raise DomainError(404, "Course not found")
    data = svc.course_json(course)
    data["sections"] = svc.published_only_view(svc.sections_of(db, course), db)
    return data


@router.patch("/courses/{course_id}")
def patch_course(
    course_id: int,
    body: CoursePatch,
    user: User = Depends(require_role(*AUTHORS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Change course details. Only the owner, admins, and assigned assistants may."""
    course = svc.get_course_for_edit(db, user, course_id)
    changes = body.model_dump(exclude_unset=True)
    if "access_days" in changes:
        if user.role != "admin":
            raise DomainError(403, "Only admins can change recording days")
        days = changes["access_days"]
        if days is not None and not (1 <= days <= 365):
            raise DomainError(422, "Recording days must be between 1 and 365")
    return svc.course_json(svc.update_course(db, course, changes))


@router.post("/courses/{course_id}/staff", status_code=201)
def add_assistant(
    course_id: int,
    body: StaffIn,
    user: User = Depends(require_role("instructor", "admin")),
    db: DbSession = Depends(get_db),
) -> dict:
    """Assign an assistant to a course. Only the owner or an admin may."""
    course = db.get(Course, course_id)
    if course is None:
        raise DomainError(404, "Course not found")
    if user.role != "admin" and course.instructor_id != user.id:
        raise DomainError(403, "Only the course owner can add assistants")
    svc.add_staff(db, course, body.user_id)
    return {"course_id": course.id, "user_id": body.user_id}


@router.post("/courses/{course_id}/publish")
def publish_course(
    course_id: int,
    user: User = Depends(require_role("instructor", "admin")),
    db: DbSession = Depends(get_db),
) -> dict:
    """Make the course visible in the catalog. Needs at least one lesson and a cover image."""
    course = db.get(Course, course_id)
    if course is None:
        raise DomainError(404, "Course not found")
    if user.role != "admin" and course.instructor_id != user.id:
        raise DomainError(403, "Only the course owner can publish")
    return svc.course_json(svc.publish(db, course))


@router.post("/courses/{course_id}/unpublish")
def unpublish_course(
    course_id: int,
    user: User = Depends(require_role("instructor", "admin")),
    db: DbSession = Depends(get_db),
) -> dict:
    """Hide the course from the catalog again."""
    course = db.get(Course, course_id)
    if course is None:
        raise DomainError(404, "Course not found")
    if user.role != "admin" and course.instructor_id != user.id:
        raise DomainError(403, "Only the course owner can unpublish")
    return svc.course_json(svc.unpublish(db, course))


@router.post("/courses/{course_id}/cover")
async def upload_cover(
    course_id: int,
    file: UploadFile = File(...),
    user: User = Depends(require_role(*AUTHORS)),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_file_storage),
) -> dict:
    """Upload a PNG or JPEG cover of up to 2 MB."""
    course = svc.get_course_for_edit(db, user, course_id)
    data = await file.read(svc.MAX_COVER_BYTES + 1)
    url = svc.save_cover(db, course, data, file.content_type or "", storage)
    return {"cover_url": url}


@router.post("/courses/{course_id}/sections", status_code=201)
def create_section(
    course_id: int,
    body: SectionIn,
    user: User = Depends(require_role(*AUTHORS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Add a section at the end of the course."""
    course = svc.get_course_for_edit(db, user, course_id)
    section = svc.create_section(db, course, body.title)
    return {"id": section.id, "title": section.title, "position": section.position}


@router.post("/courses/{course_id}/sections/order")
def reorder_sections(
    course_id: int,
    body: OrderIn,
    user: User = Depends(require_role(*AUTHORS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Set the order of sections. Send every section id exactly once."""
    course = svc.get_course_for_edit(db, user, course_id)
    svc.reorder(db, body.section_ids, svc.sections_of(db, course), "section")
    return {"ok": True}


@router.patch("/sections/{section_id}")
def rename_section(
    section_id: int,
    body: SectionIn,
    user: User = Depends(require_role(*AUTHORS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Change a section's title."""
    section = svc.get_section_for_edit(db, user, section_id)
    if not body.title.strip():
        raise DomainError(422, "Title is required")
    section.title = body.title.strip()
    db.commit()
    return {"id": section.id, "title": section.title, "position": section.position}


@router.delete("/sections/{section_id}", status_code=204)
def delete_section(
    section_id: int,
    user: User = Depends(require_role(*AUTHORS)),
    db: DbSession = Depends(get_db),
) -> Response:
    """Delete a section and its lessons."""
    section = svc.get_section_for_edit(db, user, section_id)
    db.delete(section)
    db.commit()
    return Response(status_code=204)


@router.post("/sections/{section_id}/lessons", status_code=201)
def create_lesson(
    section_id: int,
    body: LessonIn,
    user: User = Depends(require_role(*AUTHORS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Add a text, video link, or file lesson at the end of a section."""
    section = svc.get_section_for_edit(db, user, section_id)
    return _lesson_json(
        svc.create_lesson(
            db, section, body.title, body.content_type, body.body, body.is_required
        )
    )


@router.post("/sections/{section_id}/lessons/order")
def reorder_lessons(
    section_id: int,
    body: OrderIn,
    user: User = Depends(require_role(*AUTHORS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Set the order of lessons inside a section. Send every lesson id exactly once."""
    section = svc.get_section_for_edit(db, user, section_id)
    existing = db.scalars(select(Lesson).where(Lesson.section_id == section.id)).all()
    svc.reorder(db, body.lesson_ids, existing, "lesson")
    return {"ok": True}


@router.patch("/lessons/{lesson_id}")
def patch_lesson(
    lesson_id: int,
    body: LessonPatch,
    user: User = Depends(require_role(*AUTHORS)),
    db: DbSession = Depends(get_db),
) -> dict:
    """Change a lesson's title, body, or whether it is required. The lesson type cannot change."""
    lesson = svc.get_lesson_for_edit(db, user, lesson_id)
    changes = body.model_dump(exclude_unset=True)
    if "title" in changes:
        if not (changes["title"] or "").strip():
            raise DomainError(422, "Title is required")
        lesson.title = changes["title"].strip()
    if "body" in changes:
        svc.check_lesson_content(lesson.content_type, changes["body"])
        lesson.body = changes["body"]
    if "is_required" in changes and changes["is_required"] is not None:
        lesson.is_required = changes["is_required"]
    db.commit()
    return _lesson_json(lesson)


@router.delete("/lessons/{lesson_id}", status_code=204)
def delete_lesson(
    lesson_id: int,
    user: User = Depends(require_role(*AUTHORS)),
    db: DbSession = Depends(get_db),
) -> Response:
    """Delete one lesson."""
    lesson = svc.get_lesson_for_edit(db, user, lesson_id)
    db.delete(lesson)
    db.commit()
    return Response(status_code=204)
