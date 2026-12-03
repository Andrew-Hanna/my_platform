"""Course authoring rules: who may edit, slugs, lesson checks, publishing, and the catalog. No HTTP code here."""

import re
import uuid
from datetime import UTC, datetime
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.adapters.storage import FileStorage
from app.errors import DomainError
from app.models import Category, Course, CourseStaff, Lesson, Section, User

MAX_COVER_BYTES = 2 * 1024 * 1024
COVER_TYPES = {"image/png": "png", "image/jpeg": "jpg"}
VIDEO_HOSTS = ("youtube.com", "youtu.be", "vimeo.com", "zoom.us")
LESSON_TYPES = {"text", "video_link", "file", "quiz"}


def now() -> datetime:
    return datetime.now(UTC)


def slugify(text: str, fallback: str) -> str:
    """Lowercase, hyphen-separated slug. Falls back when nothing usable is left."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug or fallback)[:120]


def unique_slug(db: DbSession, base: str) -> str:
    """Add -2, -3, ... until the slug is free."""
    slug, number = base, 2
    while db.scalar(select(Course.id).where(Course.slug == slug)) is not None:
        slug = f"{base}-{number}"
        number += 1
    return slug


def can_manage(db: DbSession, user: User, course: Course) -> bool:
    """Admins, the course's instructor, and assistants assigned to the course may edit it."""
    if user.role == "admin" or course.instructor_id == user.id:
        return True
    if user.role == "assistant":
        return (
            db.scalar(
                select(CourseStaff.id).where(
                    CourseStaff.course_id == course.id, CourseStaff.user_id == user.id
                )
            )
            is not None
        )
    return False


def get_course_for_edit(db: DbSession, user: User, course_id: int) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        raise DomainError(404, "Course not found")
    if not can_manage(db, user, course):
        raise DomainError(403, "You do not have permission to change this course")
    return course


def get_section_for_edit(db: DbSession, user: User, section_id: int) -> Section:
    section = db.get(Section, section_id)
    if section is None:
        raise DomainError(404, "Section not found")
    get_course_for_edit(db, user, section.course_id)
    return section


def get_lesson_for_edit(db: DbSession, user: User, lesson_id: int) -> Lesson:
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise DomainError(404, "Lesson not found")
    get_section_for_edit(db, user, lesson.section_id)
    return lesson


def course_json(course: Course) -> dict:
    return {
        "id": course.id,
        "title": course.title,
        "slug": course.slug,
        "short_description": course.short_description,
        "description": course.description,
        "cover_url": course.cover_url,
        "level": course.level,
        "language": course.language,
        "category_id": course.category_id,
        "instructor_id": course.instructor_id,
        "status": course.status,
        "published_at": course.published_at.isoformat()
        if course.published_at
        else None,
        "access_days": course.access_days,
    }


def create_course(
    db: DbSession,
    instructor: User,
    title: str,
    short_description: str,
    description: str,
    category_id: int | None,
    level: str | None,
) -> Course:
    if not title.strip():
        raise DomainError(422, "Title is required")
    if category_id is not None and db.get(Category, category_id) is None:
        raise DomainError(422, "Category does not exist")
    created = now()
    course = Course(
        title=title.strip(),
        slug=unique_slug(db, slugify(title, "course")),
        short_description=short_description,
        description=description,
        level=level,
        category_id=category_id,
        instructor_id=instructor.id,
        status="draft",
        created_at=created,
        updated_at=created,
    )
    db.add(course)
    db.commit()
    return course


def update_course(db: DbSession, course: Course, changes: dict) -> Course:
    if "title" in changes:
        if not (changes["title"] or "").strip():
            raise DomainError(422, "Title is required")
        changes["title"] = changes["title"].strip()
    if (
        changes.get("category_id") is not None
        and db.get(Category, changes["category_id"]) is None
    ):
        raise DomainError(422, "Category does not exist")
    for field, value in changes.items():
        setattr(course, field, value)
    course.updated_at = now()
    db.commit()
    return course


def add_staff(db: DbSession, course: Course, user_id: int) -> None:
    user = db.get(User, user_id)
    if user is None or user.role != "assistant":
        raise DomainError(422, "Only assistant accounts can be added to a course")
    exists = db.scalar(
        select(CourseStaff.id).where(
            CourseStaff.course_id == course.id, CourseStaff.user_id == user_id
        )
    )
    if exists is not None:
        raise DomainError(409, "This assistant is already on the course")
    db.add(CourseStaff(course_id=course.id, user_id=user_id))
    db.commit()


def next_position(db: DbSession, model, parent_column, parent_id: int) -> int:
    current = db.scalar(
        select(func.max(model.position)).where(parent_column == parent_id)
    )
    return 0 if current is None else current + 1


def create_section(db: DbSession, course: Course, title: str) -> Section:
    if not title.strip():
        raise DomainError(422, "Title is required")
    section = Section(
        course_id=course.id,
        title=title.strip(),
        position=next_position(db, Section, Section.course_id, course.id),
    )
    db.add(section)
    db.commit()
    return section


def reorder(db: DbSession, ids: list[int], existing: list, label: str) -> None:
    """Set positions so they follow the given id list. The list must hold every item exactly once."""
    current_ids = sorted(item.id for item in existing)
    if sorted(ids) != current_ids or len(set(ids)) != len(ids):
        raise DomainError(422, f"Send every {label} id exactly once")
    by_id = {item.id: item for item in existing}
    for position, item_id in enumerate(ids):
        by_id[item_id].position = position
    db.commit()


def check_lesson_content(content_type: str, body: str | None) -> None:
    if content_type not in LESSON_TYPES:
        raise DomainError(422, "Lesson type must be text, video_link, file, or quiz")
    if content_type == "video_link":
        parsed = urlparse(body or "")
        host = (parsed.hostname or "").lower()
        allowed = parsed.scheme == "https" and any(
            host == h or host.endswith("." + h) for h in VIDEO_HOSTS
        )
        if not allowed:
            raise DomainError(
                422, "Video links must be https links to YouTube, Vimeo, or Zoom"
            )
    if content_type == "file" and not (body or "").strip():
        raise DomainError(422, "A file lesson needs a file reference")


def create_lesson(
    db: DbSession,
    section: Section,
    title: str,
    content_type: str,
    body: str | None,
    is_required: bool,
) -> Lesson:
    if not title.strip():
        raise DomainError(422, "Title is required")
    check_lesson_content(content_type, body)
    lesson = Lesson(
        section_id=section.id,
        title=title.strip(),
        content_type=content_type,
        body=body,
        position=next_position(db, Lesson, Lesson.section_id, section.id),
        is_required=is_required,
    )
    db.add(lesson)
    db.commit()
    return lesson


def publish(db: DbSession, course: Course) -> Course:
    lesson_count = db.scalar(
        select(func.count(Lesson.id))
        .join(Section, Section.id == Lesson.section_id)
        .where(Section.course_id == course.id)
    )
    if not lesson_count:
        raise DomainError(422, "Add at least one lesson before publishing")
    if not course.cover_url:
        raise DomainError(422, "Add a cover image before publishing")
    course.status = "published"
    course.published_at = now()
    course.updated_at = now()
    db.commit()
    return course


def unpublish(db: DbSession, course: Course) -> Course:
    course.status = "draft"
    course.updated_at = now()
    db.commit()
    return course


def save_cover(
    db: DbSession, course: Course, data: bytes, content_type: str, storage: FileStorage
) -> str:
    if content_type not in COVER_TYPES:
        raise DomainError(422, "Cover must be a PNG or JPEG image")
    if len(data) > MAX_COVER_BYTES:
        raise DomainError(413, "Cover image must be 2 MB or smaller")
    filename = f"{uuid.uuid4().hex}.{COVER_TYPES[content_type]}"
    storage.save(f"covers/{filename}", data)
    course.cover_url = f"/media/covers/{filename}"
    course.updated_at = now()
    db.commit()
    return course.cover_url


def published_only_view(section_list: list[Section], db: DbSession) -> list[dict]:
    """Sections with lesson titles only. Lesson bodies never leave the server through the catalog."""
    result = []
    for section in section_list:
        lessons = db.scalars(
            select(Lesson)
            .where(Lesson.section_id == section.id)
            .order_by(Lesson.position)
        ).all()
        result.append(
            {
                "id": section.id,
                "title": section.title,
                "position": section.position,
                "lessons": [
                    {
                        "id": lesson.id,
                        "title": lesson.title,
                        "content_type": lesson.content_type,
                        "is_required": lesson.is_required,
                    }
                    for lesson in lessons
                ],
            }
        )
    return result


def sections_of(db: DbSession, course: Course) -> list[Section]:
    return list(
        db.scalars(
            select(Section)
            .where(Section.course_id == course.id)
            .order_by(Section.position)
        ).all()
    )


def catalog_items(db: DbSession, q: str | None, category_id: int | None) -> list[dict]:
    query = (
        select(Course, Category.name, User.name)
        .outerjoin(Category, Category.id == Course.category_id)
        .join(User, User.id == Course.instructor_id)
        .where(Course.status == "published")
        .order_by(Course.published_at.desc())
    )
    if q:
        needle = f"%{q.lower()}%"
        query = query.where(
            func.lower(Course.title).like(needle)
            | func.lower(Course.short_description).like(needle)
        )
    if category_id is not None:
        query = query.where(Course.category_id == category_id)
    items = []
    for course, category_name, instructor_name in db.execute(query).all():
        items.append(
            {
                "id": course.id,
                "title": course.title,
                "slug": course.slug,
                "short_description": course.short_description,
                "instructor_name": instructor_name,
                "category": category_name,
                "cover_url": course.cover_url,
                "level": course.level,
            }
        )
    return items
