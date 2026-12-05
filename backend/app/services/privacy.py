"""Privacy rules: a person's export of their own data, and an admin's deletion of an account (H6.7). No HTTP code here.

Deletion keeps the user row (so course, grading and audit records still point at a valid id) but
replaces the name and email and removes everything personal. Audit rows are kept on purpose: they
record admin actions, and the deletion itself is written to them.
"""

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session as DbSession

from app.adapters.storage import FileStorage
from app.errors import DomainError
from app.models import (
    AccessGrant,
    Attendance,
    Booklet,
    BookletStaff,
    Course,
    CourseStaff,
    Enrollment,
    Invite,
    Lesson,
    LessonProgress,
    LiveSession,
    LoginAttempt,
    PasswordReset,
    QuizAnswer,
    QuizAnswerOption,
    QuizAttempt,
    User,
)
from app.models import Session as LoginSession
from app.services.admin import audit

DELETED_NAME = "Deleted user"
STORAGE_FAILED = (
    "We could not remove the stored files, so nothing was deleted. Please try again."
)


def export_user_data(db: DbSession, user: User) -> dict:
    """Everything the system holds about this person, as plain data. Passwords and session tokens are never included."""
    enrollments = db.execute(
        select(Course.title, Enrollment.status, Enrollment.enrolled_at)
        .join(Course, Course.id == Enrollment.course_id)
        .where(Enrollment.user_id == user.id)
        .order_by(Enrollment.enrolled_at)
    ).all()
    progress = db.execute(
        select(
            Course.title,
            Lesson.title,
            LessonProgress.completed_at,
            LessonProgress.last_viewed_at,
        )
        .join(Enrollment, Enrollment.id == LessonProgress.enrollment_id)
        .join(Course, Course.id == Enrollment.course_id)
        .join(Lesson, Lesson.id == LessonProgress.lesson_id)
        .where(Enrollment.user_id == user.id)
        .order_by(Course.title, Lesson.title)
    ).all()
    attempts = db.scalars(
        select(QuizAttempt)
        .where(QuizAttempt.user_id == user.id)
        .order_by(QuizAttempt.started_at)
    ).all()
    attendance = db.execute(
        select(LiveSession.title, Attendance.method, Attendance.checked_in_at)
        .join(LiveSession, LiveSession.id == Attendance.session_id)
        .where(Attendance.user_id == user.id)
        .order_by(Attendance.checked_in_at)
    ).all()
    return {
        "profile": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "created_at": user.created_at.isoformat(),
        },
        "enrollments": [
            {
                "course_title": title,
                "status": status,
                "enrolled_at": enrolled_at.isoformat(),
            }
            for title, status, enrolled_at in enrollments
        ],
        "lesson_progress": [
            {
                "course_title": course_title,
                "lesson_title": lesson_title,
                "completed": completed_at is not None,
                "completed_at": completed_at.isoformat() if completed_at else None,
                "last_viewed_at": last_viewed_at.isoformat()
                if last_viewed_at
                else None,
            }
            for course_title, lesson_title, completed_at, last_viewed_at in progress
        ],
        "quiz_attempts": [
            {
                "status": attempt.status,
                "started_at": attempt.started_at.isoformat(),
                "submitted_at": attempt.submitted_at.isoformat()
                if attempt.submitted_at
                else None,
                "answers": [
                    {"text": answer.text, "file_name": answer.file_name}
                    for answer in db.scalars(
                        select(QuizAnswer).where(QuizAnswer.attempt_id == attempt.id)
                    ).all()
                ],
            }
            for attempt in attempts
        ],
        "attendance": [
            {
                "session_title": title,
                "method": method,
                "checked_in_at": checked_in_at.isoformat(),
            }
            for title, method, checked_in_at in attendance
        ],
    }


def delete_account(
    db: DbSession, actor: User, user_id: int, storage: FileStorage
) -> None:
    """Delete a person's personal data and anonymise their account. Refused for own account and for owners of courses."""
    if user_id == actor.id:
        raise DomainError(409, "You cannot delete your own account")
    user = db.get(User, user_id)
    if user is None:
        raise DomainError(404, "User not found")
    owns_courses = db.scalar(
        select(Course.id).where(Course.instructor_id == user.id).limit(1)
    )
    owns_booklets = db.scalar(
        select(Booklet.id).where(Booklet.owner_id == user.id).limit(1)
    )
    if owns_courses is not None or owns_booklets is not None:
        raise DomainError(
            409,
            "This person still owns courses or booklets. Reassign or unpublish them first.",
        )

    # Files first: if storage fails, nothing in the database has changed and the admin can try again.
    file_keys = db.scalars(
        select(QuizAnswer.file_key)
        .join(QuizAttempt, QuizAttempt.id == QuizAnswer.attempt_id)
        .where(QuizAttempt.user_id == user.id, QuizAnswer.file_key.is_not(None))
    ).all()
    for key in file_keys:
        try:
            storage.delete(key)
        except Exception as error:
            raise DomainError(503, STORAGE_FAILED) from error

    email = user.email
    enrollment_ids = select(Enrollment.id).where(Enrollment.user_id == user.id)
    attempt_ids = select(QuizAttempt.id).where(QuizAttempt.user_id == user.id)
    answer_ids = select(QuizAnswer.id).where(QuizAnswer.attempt_id.in_(attempt_ids))

    db.execute(
        delete(QuizAnswerOption).where(QuizAnswerOption.answer_id.in_(answer_ids))
    )
    db.execute(delete(QuizAnswer).where(QuizAnswer.attempt_id.in_(attempt_ids)))
    db.execute(
        update(QuizAnswer)
        .where(QuizAnswer.graded_by_id == user.id)
        .values(graded_by_id=None)
    )
    db.execute(delete(QuizAttempt).where(QuizAttempt.user_id == user.id))
    db.execute(
        delete(LessonProgress).where(LessonProgress.enrollment_id.in_(enrollment_ids))
    )
    db.execute(delete(Enrollment).where(Enrollment.user_id == user.id))
    db.execute(delete(Attendance).where(Attendance.user_id == user.id))
    db.execute(delete(AccessGrant).where(AccessGrant.user_id == user.id))
    db.execute(
        update(AccessGrant)
        .where(AccessGrant.granted_by_id == user.id)
        .values(granted_by_id=None)
    )
    db.execute(delete(CourseStaff).where(CourseStaff.user_id == user.id))
    db.execute(delete(BookletStaff).where(BookletStaff.user_id == user.id))
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    db.execute(delete(Invite).where(Invite.user_id == user.id))
    db.execute(
        update(Invite).where(Invite.created_by_id == user.id).values(created_by_id=None)
    )
    db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
    db.execute(delete(LoginAttempt).where(LoginAttempt.email == email))

    user.name = DELETED_NAME
    user.email = f"deleted-{user.id}@deleted.invalid"
    user.password_hash = None
    user.email_verified_at = None
    user.status = "deleted"
    audit(db, actor, "user.deleted", "user", user.id, {"files_removed": len(file_keys)})
    db.commit()
