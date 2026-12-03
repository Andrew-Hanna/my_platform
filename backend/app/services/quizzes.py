"""Quiz rules: settings, questions, attempts and deadlines, auto-grading, essay uploads, manual grading, and results. No HTTP code here."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.adapters.storage import FileStorage
from app.config import cached_settings
from app.errors import DomainError
from app.models import (
    Course,
    Lesson,
    Option,
    Question,
    Quiz,
    QuizAnswer,
    QuizAnswerOption,
    QuizAttempt,
    Section,
    User,
)
from app.services.courses import can_manage, get_lesson_for_edit
from app.services.enrollment import active_enrollment

QUESTION_TYPES = {"single", "multiple", "true_false", "essay"}
AUTO_TYPES = {"single", "multiple", "true_false"}
IN_PROGRESS = "in_progress"
SUBMITTED = "submitted"
PDF = "application/pdf"
IMAGE_TYPES = {
    "image/png": (b"\x89PNG\r\n\x1a\n", "png"),
    "image/jpeg": (b"\xff\xd8\xff", "jpg"),
}


def now() -> datetime:
    """The clock used for deadlines. Tests replace it."""
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


# --- lookups and visibility ---


def quiz_lesson(db: DbSession, lesson_id: int) -> tuple[Lesson, Quiz]:
    lesson = db.get(Lesson, lesson_id)
    if lesson is None or lesson.content_type != "quiz":
        raise DomainError(404, "Quiz not found")
    quiz = db.scalar(select(Quiz).where(Quiz.lesson_id == lesson.id))
    if quiz is None:
        raise DomainError(404, "Quiz not found")
    return lesson, quiz


def manage_quiz_lesson(
    db: DbSession, user: User, lesson_id: int
) -> tuple[Lesson, Quiz]:
    """A quiz lesson the caller may edit (instructor owner, assigned assistant, or admin)."""
    lesson = get_lesson_for_edit(db, user, lesson_id)
    if lesson.content_type != "quiz":
        raise DomainError(422, "This lesson is not a quiz")
    quiz = db.scalar(select(Quiz).where(Quiz.lesson_id == lesson.id))
    if quiz is None:
        quiz = Quiz(lesson_id=lesson.id)
        db.add(quiz)
        db.commit()
    return lesson, quiz


def _course_of(db: DbSession, lesson: Lesson) -> Course:
    section = db.get(Section, lesson.section_id)
    return db.get(Course, section.course_id)


def _visible_quiz(
    db: DbSession, user: User, lesson_id: int
) -> tuple[Lesson, Quiz, bool]:
    """Returns (lesson, quiz, is_manager). Students see a quiz only when its course is published."""
    lesson, quiz = quiz_lesson(db, lesson_id)
    course = _course_of(db, lesson)
    manager = can_manage(db, user, course)
    if not manager and course.status != "published":
        raise DomainError(404, "Quiz not found")
    if not manager and active_enrollment(db, user.id, course.id) is None:
        raise DomainError(403, "Enroll in this course to take this quiz")
    return lesson, quiz, manager


# --- settings and questions (managers) ---


def save_settings(
    db: DbSession,
    user: User,
    lesson_id: int,
    pass_percent: int,
    max_attempts: int | None,
    show_answers: bool,
    time_limit_minutes: int | None,
) -> Quiz:
    _, quiz = manage_quiz_lesson(db, user, lesson_id)
    if not 0 <= pass_percent <= 100:
        raise DomainError(422, "Pass mark must be between 0 and 100 percent")
    quiz.pass_percent = pass_percent
    quiz.max_attempts = max_attempts
    quiz.show_answers = show_answers
    quiz.time_limit_minutes = time_limit_minutes
    db.commit()
    return quiz


def _check_options(question_type: str, options: list) -> None:
    correct = sum(1 for option in options if option.is_correct)
    if question_type == "essay":
        if options:
            raise DomainError(422, "Essay questions have no answer options")
        return
    if question_type == "true_false":
        if len(options) != 2 or correct != 1:
            raise DomainError(
                422,
                "True or false questions need two options with exactly one correct answer",
            )
        return
    if len(options) < 2:
        raise DomainError(422, "Choice questions need at least two options")
    if question_type == "single" and correct != 1:
        raise DomainError(
            422, "A single-choice question needs exactly one correct answer"
        )
    if question_type == "multiple" and correct < 1:
        raise DomainError(
            422, "A multiple-choice question needs at least one correct answer"
        )


def add_question(
    db: DbSession,
    user: User,
    lesson_id: int,
    text: str,
    question_type: str,
    points: int,
    options: list[tuple[str, bool]],
) -> Question:
    _, quiz = manage_quiz_lesson(db, user, lesson_id)
    if question_type not in QUESTION_TYPES:
        raise DomainError(
            422, "Question type must be single, multiple, true_false, or essay"
        )
    if not 1 <= points <= 100:
        raise DomainError(422, "Points must be between 1 and 100")
    checked = [Option(text=t, is_correct=c) for t, c in options]
    _check_options(question_type, checked)
    position = (
        db.scalar(
            select(Question.position)
            .where(Question.quiz_id == quiz.id)
            .order_by(Question.position.desc())
            .limit(1)
        )
        or 0
    ) + 1
    question = Question(
        quiz_id=quiz.id,
        text=text.strip(),
        type=question_type,
        points=points,
        position=position,
    )
    db.add(question)
    db.flush()
    for index, option in enumerate(checked, start=1):
        option.question_id = question.id
        option.position = index
        db.add(option)
    db.commit()
    return question


def delete_question(
    db: DbSession, user: User, lesson_id: int, question_id: int
) -> None:
    _, quiz = manage_quiz_lesson(db, user, lesson_id)
    question = db.get(Question, question_id)
    if question is None or question.quiz_id != quiz.id:
        raise DomainError(404, "Question not found")
    db.delete(question)
    db.commit()


def questions_of(db: DbSession, quiz: Quiz) -> list[Question]:
    return list(
        db.scalars(
            select(Question)
            .where(Question.quiz_id == quiz.id)
            .order_by(Question.position, Question.id)
        )
    )


def options_of(db: DbSession, question: Question) -> list[Option]:
    return list(
        db.scalars(
            select(Option)
            .where(Option.question_id == question.id)
            .order_by(Option.position, Option.id)
        )
    )


def question_json(db: DbSession, question: Question, manager: bool) -> dict:
    options = []
    for option in options_of(db, question):
        item = {"id": option.id, "text": option.text}
        if manager:
            item["is_correct"] = option.is_correct
        options.append(item)
    return {
        "id": question.id,
        "text": question.text,
        "type": question.type,
        "points": question.points,
        "position": question.position,
        "options": options,
    }


def quiz_json(db: DbSession, lesson: Lesson, quiz: Quiz, manager: bool) -> dict:
    return {
        "id": quiz.id,
        "lesson_id": lesson.id,
        "pass_percent": quiz.pass_percent,
        "max_attempts": quiz.max_attempts,
        "show_answers": quiz.show_answers,
        "time_limit_minutes": quiz.time_limit_minutes,
        "total_points": sum(q.points for q in questions_of(db, quiz)),
        "questions": [question_json(db, q, manager) for q in questions_of(db, quiz)],
    }


def quiz_view(db: DbSession, user: User, lesson_id: int) -> dict:
    lesson, quiz, manager = _visible_quiz(db, user, lesson_id)
    return quiz_json(db, lesson, quiz, manager)


# --- attempts ---


def _deadline_for(quiz: Quiz, started: datetime) -> datetime | None:
    if quiz.time_limit_minutes is None:
        return None
    return started + timedelta(minutes=quiz.time_limit_minutes)


def _past_deadline(attempt: QuizAttempt) -> bool:
    return attempt.deadline is not None and now() >= _aware(attempt.deadline)


def _own_attempt(db: DbSession, user: User, attempt_id: int) -> QuizAttempt:
    attempt = db.get(QuizAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise DomainError(404, "Attempt not found")
    return attempt


def _quiz_of_attempt(db: DbSession, attempt: QuizAttempt) -> tuple[Lesson, Quiz]:
    quiz = db.get(Quiz, attempt.quiz_id)
    lesson = db.get(Lesson, quiz.lesson_id)
    return lesson, quiz


def start_attempt(
    db: DbSession, user: User, lesson_id: int
) -> tuple[QuizAttempt, bool]:
    """Start an attempt, or return the open one. Returns (attempt, created)."""
    _, quiz, manager = _visible_quiz(db, user, lesson_id)
    if manager:
        raise DomainError(403, "Managers do not take quizzes")
    open_attempt = db.scalar(
        select(QuizAttempt).where(
            QuizAttempt.quiz_id == quiz.id,
            QuizAttempt.user_id == user.id,
            QuizAttempt.status == IN_PROGRESS,
        )
    )
    if open_attempt is not None:
        if not _past_deadline(open_attempt):
            return open_attempt, False
        finalize(db, open_attempt)
    if quiz.max_attempts is not None:
        submitted = len(
            list(
                db.scalars(
                    select(QuizAttempt.id).where(
                        QuizAttempt.quiz_id == quiz.id,
                        QuizAttempt.user_id == user.id,
                        QuizAttempt.status == SUBMITTED,
                    )
                )
            )
        )
        if submitted >= quiz.max_attempts:
            raise DomainError(409, "No attempts left")
    started = now()
    attempt = QuizAttempt(
        quiz_id=quiz.id,
        user_id=user.id,
        status=IN_PROGRESS,
        started_at=started,
        deadline=_deadline_for(quiz, started),
    )
    db.add(attempt)
    db.commit()
    return attempt, True


def attempt_json(db: DbSession, attempt: QuizAttempt, viewer: User) -> dict:
    lesson, quiz = _quiz_of_attempt(db, attempt)
    manager = can_manage(db, viewer, _course_of(db, lesson))
    questions = [question_json(db, q, manager) for q in questions_of(db, quiz)]
    body = {
        "id": attempt.id,
        "lesson_id": lesson.id,
        "status": attempt.status,
        "started_at": attempt.started_at.isoformat(),
        "deadline": attempt.deadline.isoformat() if attempt.deadline else None,
        "submitted_at": attempt.submitted_at.isoformat()
        if attempt.submitted_at
        else None,
        "questions": questions,
        "answers": _answers_json(db, attempt),
        "result": result_json(db, attempt),
    }
    return body


def get_attempt(db: DbSession, viewer: User, attempt_id: int) -> QuizAttempt:
    attempt = db.get(QuizAttempt, attempt_id)
    if attempt is None:
        raise DomainError(404, "Attempt not found")
    lesson, _ = _quiz_of_attempt(db, attempt)
    if attempt.user_id != viewer.id and not can_manage(
        db, viewer, _course_of(db, lesson)
    ):
        raise DomainError(404, "Attempt not found")
    if attempt.status == IN_PROGRESS and _past_deadline(attempt):
        finalize(db, attempt)
    return attempt


def _answers_json(db: DbSession, attempt: QuizAttempt) -> list[dict]:
    rows = db.scalars(
        select(QuizAnswer).where(QuizAnswer.attempt_id == attempt.id)
    ).all()
    out = []
    for answer in rows:
        chosen = list(
            db.scalars(
                select(QuizAnswerOption.option_id).where(
                    QuizAnswerOption.answer_id == answer.id
                )
            )
        )
        out.append(
            {
                "question_id": answer.question_id,
                "option_ids": chosen,
                "text": answer.text,
                "file_name": answer.file_name,
                "points": answer.points_awarded,
                "feedback": answer.feedback,
                "graded": answer.points_awarded is not None,
            }
        )
    return out


def save_answers(
    db: DbSession, user: User, attempt_id: int, answers: list
) -> QuizAttempt:
    attempt = _own_attempt(db, user, attempt_id)
    if attempt.status != IN_PROGRESS:
        raise DomainError(409, "This attempt is already submitted")
    if _past_deadline(attempt):
        finalize(db, attempt)
        raise DomainError(409, "Time is up")
    _, quiz = _quiz_of_attempt(db, attempt)
    questions = {q.id: q for q in questions_of(db, quiz)}
    for item in answers:
        question = questions.get(item.question_id)
        if question is None:
            raise DomainError(422, "That question is not part of this quiz")
        answer = db.scalar(
            select(QuizAnswer).where(
                QuizAnswer.attempt_id == attempt.id,
                QuizAnswer.question_id == question.id,
            )
        )
        if answer is None:
            answer = QuizAnswer(attempt_id=attempt.id, question_id=question.id)
            db.add(answer)
            db.flush()
        if question.type == "essay":
            answer.text = item.text
            continue
        valid_ids = {o.id for o in options_of(db, question)}
        if any(option_id not in valid_ids for option_id in item.option_ids):
            raise DomainError(422, "That option is not part of this question")
        for old in db.scalars(
            select(QuizAnswerOption).where(QuizAnswerOption.answer_id == answer.id)
        ).all():
            db.delete(old)
        db.flush()
        for option_id in sorted(set(item.option_ids)):
            db.add(QuizAnswerOption(answer_id=answer.id, option_id=option_id))
    db.commit()
    return attempt


def _essay_extension(content_type: str | None, data: bytes) -> str:
    """The file extension for an allowed essay upload. Raises 415 for anything else."""
    if content_type == PDF and data.startswith(b"%PDF"):
        return "pdf"
    if content_type in IMAGE_TYPES:
        signature, ext = IMAGE_TYPES[content_type]
        if data.startswith(signature):
            return ext
    raise DomainError(415, "Only PDF or image files are allowed")


def upload_essay_file(
    db: DbSession,
    storage: FileStorage,
    user: User,
    attempt_id: int,
    question_id: int,
    data: bytes,
    content_type: str | None,
    file_name: str,
) -> QuizAnswer:
    attempt = _own_attempt(db, user, attempt_id)
    if attempt.status != IN_PROGRESS:
        raise DomainError(409, "This attempt is already submitted")
    if _past_deadline(attempt):
        finalize(db, attempt)
        raise DomainError(409, "Time is up")
    _, quiz = _quiz_of_attempt(db, attempt)
    question = db.get(Question, question_id)
    if question is None or question.quiz_id != quiz.id:
        raise DomainError(404, "Question not found")
    if question.type != "essay":
        raise DomainError(422, "Files can only be attached to essay questions")
    if len(data) > cached_settings().essay_max_bytes:
        raise DomainError(413, "File is too large")
    ext = _essay_extension(content_type, data)
    answer = db.scalar(
        select(QuizAnswer).where(
            QuizAnswer.attempt_id == attempt.id, QuizAnswer.question_id == question.id
        )
    )
    if answer is None:
        answer = QuizAnswer(attempt_id=attempt.id, question_id=question.id)
        db.add(answer)
    key = f"quizzes/attempts/{attempt.id}/{question.id}-{uuid.uuid4().hex}.{ext}"
    storage.save(key, data)
    answer.file_key = key
    answer.file_name = file_name[:255]
    db.commit()
    return answer


def finalize(db: DbSession, attempt: QuizAttempt) -> None:
    """Grade the automatic questions from the saved answers and close the attempt."""
    _, quiz = _quiz_of_attempt(db, attempt)
    for question in questions_of(db, quiz):
        if question.type not in AUTO_TYPES:
            continue
        answer = db.scalar(
            select(QuizAnswer).where(
                QuizAnswer.attempt_id == attempt.id,
                QuizAnswer.question_id == question.id,
            )
        )
        if answer is None:
            if question.type in AUTO_TYPES:
                answer = QuizAnswer(attempt_id=attempt.id, question_id=question.id)
                db.add(answer)
                db.flush()
            else:
                continue
        chosen = set(
            db.scalars(
                select(QuizAnswerOption.option_id).where(
                    QuizAnswerOption.answer_id == answer.id
                )
            )
        )
        correct = {o.id for o in options_of(db, question) if o.is_correct}
        answer.points_awarded = question.points if chosen == correct and correct else 0
    attempt.status = SUBMITTED
    attempt.submitted_at = now()
    db.commit()


def submit(db: DbSession, user: User, attempt_id: int) -> QuizAttempt:
    attempt = _own_attempt(db, user, attempt_id)
    if attempt.status == SUBMITTED:
        return attempt
    if _past_deadline(attempt):
        finalize(db, attempt)
        raise DomainError(409, "Time is up")
    finalize(db, attempt)
    return attempt


# --- results ---


def _tally(db: DbSession, attempt: QuizAttempt) -> dict:
    _, quiz = _quiz_of_attempt(db, attempt)
    questions = questions_of(db, quiz)
    total = sum(q.points for q in questions)
    auto = 0
    manual = 0
    essays = [q for q in questions if q.type == "essay"]
    pending = 0
    for question in questions:
        answer = db.scalar(
            select(QuizAnswer).where(
                QuizAnswer.attempt_id == attempt.id,
                QuizAnswer.question_id == question.id,
            )
        )
        awarded = answer.points_awarded if answer else None
        if question.type == "essay":
            if awarded is None:
                pending += 1
            else:
                manual += awarded
        else:
            auto += awarded or 0
    return {
        "quiz": quiz,
        "total": total,
        "auto": auto,
        "manual": manual,
        "essays": len(essays),
        "pending": pending,
    }


def result_json(db: DbSession, attempt: QuizAttempt) -> dict:
    if attempt.status != SUBMITTED:
        return {
            "auto_score": None,
            "manual_score": None,
            "total_points": None,
            "status": attempt.status,
            "result": "pending",
            "percent": None,
        }
    tally = _tally(db, attempt)
    total = tally["total"]
    if tally["pending"]:
        return {
            "auto_score": tally["auto"],
            "manual_score": None,
            "total_points": total,
            "status": SUBMITTED,
            "result": "partial",
            "percent": None,
        }
    score = tally["auto"] + tally["manual"]
    percent = 100.0 if total == 0 else round(score * 100 / total, 2)
    passed = percent >= tally["quiz"].pass_percent
    return {
        "auto_score": tally["auto"],
        "manual_score": tally["manual"] if tally["essays"] else None,
        "total_points": total,
        "status": SUBMITTED,
        "result": "passed" if passed else "failed",
        "percent": percent,
    }


def grade_essay(
    db: DbSession,
    grader: User,
    attempt_id: int,
    answer_id: int,
    points: int,
    feedback: str,
) -> QuizAnswer:
    attempt = db.get(QuizAttempt, attempt_id)
    answer = db.get(QuizAnswer, answer_id)
    if attempt is None or answer is None or answer.attempt_id != attempt.id:
        raise DomainError(404, "Answer not found")
    lesson, _quiz = _quiz_of_attempt(db, attempt)
    get_lesson_for_edit(db, grader, lesson.id)
    question = db.get(Question, answer.question_id)
    if question.type != "essay":
        raise DomainError(422, "Only essay answers are graded by hand")
    if attempt.status != SUBMITTED:
        raise DomainError(409, "This attempt is not submitted yet")
    if not 0 <= points <= question.points:
        raise DomainError(422, f"Points must be between 0 and {question.points}")
    answer.points_awarded = points
    answer.feedback = feedback
    answer.graded_by_id = grader.id
    answer.graded_at = now()
    db.commit()
    return answer


def grading_list(db: DbSession, user: User, lesson_id: int) -> list[dict]:
    lesson = get_lesson_for_edit(db, user, lesson_id)
    if lesson.content_type != "quiz":
        raise DomainError(404, "Quiz not found")
    quiz = db.scalar(select(Quiz).where(Quiz.lesson_id == lesson.id))
    if quiz is None:
        return []
    rows = []
    attempts = db.scalars(
        select(QuizAttempt).where(
            QuizAttempt.quiz_id == quiz.id, QuizAttempt.status == SUBMITTED
        )
    ).all()
    for attempt in attempts:
        student = db.get(User, attempt.user_id)
        for answer in db.scalars(
            select(QuizAnswer).where(QuizAnswer.attempt_id == attempt.id)
        ).all():
            question = db.get(Question, answer.question_id)
            if question.type != "essay":
                continue
            rows.append(
                {
                    "id": answer.id,
                    "attempt_id": attempt.id,
                    "student_name": student.name,
                    "question_text": question.text,
                    "max_points": question.points,
                    "text": answer.text,
                    "file_name": answer.file_name,
                    "points": answer.points_awarded,
                    "feedback": answer.feedback,
                    "graded": answer.points_awarded is not None,
                    "graded_by": answer.graded_by_id,
                }
            )
    return rows


def my_attempts(db: DbSession, user: User, lesson_id: int) -> dict:
    _, quiz, _ = _visible_quiz(db, user, lesson_id)
    attempts = db.scalars(
        select(QuizAttempt)
        .where(QuizAttempt.quiz_id == quiz.id, QuizAttempt.user_id == user.id)
        .order_by(QuizAttempt.id)
    ).all()
    items = []
    best = None
    for attempt in attempts:
        if attempt.status == IN_PROGRESS and _past_deadline(attempt):
            finalize(db, attempt)
        result = result_json(db, attempt)
        items.append({"id": attempt.id, "status": attempt.status, **result})
        if result["percent"] is not None and (best is None or result["percent"] > best):
            best = result["percent"]
    return {"attempts": items, "best_percent": best}
