"""Quizzes: settings, questions, attempts, essay uploads, manual grading, and results."""

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy.orm import Session as DbSession

from app.adapters.storage import FileStorage, get_file_storage
from app.deps import csrf_protect, current_user, get_db, require_role
from app.models import User
from app.schemas import AnswersIn, GradeIn, QuestionIn, QuizIn
from app.services import quizzes as svc

router = APIRouter(dependencies=[Depends(csrf_protect)])
MANAGERS = ("instructor", "assistant", "admin")


@router.put("/lessons/{lesson_id}/quiz")
def put_quiz(
    lesson_id: int,
    body: QuizIn,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    quiz = svc.save_settings(
        db,
        user,
        lesson_id,
        body.pass_percent,
        body.max_attempts,
        body.show_answers,
        body.time_limit_minutes,
    )
    lesson, _ = svc.quiz_lesson(db, lesson_id)
    return svc.quiz_json(db, lesson, quiz, manager=True)


@router.get("/lessons/{lesson_id}/quiz")
def get_quiz(
    lesson_id: int,
    user: User = Depends(current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    return svc.quiz_view(db, user, lesson_id)


@router.post("/lessons/{lesson_id}/quiz/questions", status_code=201)
def post_question(
    lesson_id: int,
    body: QuestionIn,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    options: list[tuple[str, bool]] = [
        (option.text, option.is_correct) for option in body.options
    ]
    question = svc.add_question(
        db, user, lesson_id, body.text, body.type, body.points, options
    )
    return svc.question_json(db, question, manager=True)


@router.delete("/lessons/{lesson_id}/quiz/questions/{question_id}", status_code=204)
def remove_question(
    lesson_id: int,
    question_id: int,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> Response:
    svc.delete_question(db, user, lesson_id, question_id)
    return Response(status_code=204)


@router.post("/lessons/{lesson_id}/attempts")
def start_attempt(
    lesson_id: int,
    response: Response,
    user: User = Depends(current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    attempt, created = svc.start_attempt(db, user, lesson_id)
    response.status_code = 201 if created else 200
    return svc.attempt_json(db, attempt, user)


@router.get("/lessons/{lesson_id}/attempts/mine")
def my_attempts(
    lesson_id: int,
    user: User = Depends(current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    return svc.my_attempts(db, user, lesson_id)


@router.get("/lessons/{lesson_id}/quiz/grading")
def grading(
    lesson_id: int,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> list[dict]:
    return svc.grading_list(db, user, lesson_id)


@router.get("/attempts/{attempt_id}")
def get_attempt(
    attempt_id: int,
    user: User = Depends(current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    attempt = svc.get_attempt(db, user, attempt_id)
    return svc.attempt_json(db, attempt, user)


@router.put("/attempts/{attempt_id}/answers")
def save_answers(
    attempt_id: int,
    body: AnswersIn,
    user: User = Depends(current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    attempt = svc.save_answers(db, user, attempt_id, body.answers)
    return svc.attempt_json(db, attempt, user)


@router.post("/attempts/{attempt_id}/answers/{question_id}/file")
def upload_essay(
    attempt_id: int,
    question_id: int,
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_file_storage),
) -> dict:
    data = file.file.read()
    answer = svc.upload_essay_file(
        db,
        storage,
        user,
        attempt_id,
        question_id,
        data,
        file.content_type,
        file.filename or "essay",
    )
    return {"question_id": answer.question_id, "file_name": answer.file_name}


@router.post("/attempts/{attempt_id}/submit")
def submit(
    attempt_id: int,
    user: User = Depends(current_user),
    db: DbSession = Depends(get_db),
) -> dict:
    attempt = svc.submit(db, user, attempt_id)
    return svc.attempt_json(db, attempt, user)


@router.post("/attempts/{attempt_id}/answers/{answer_id}/grade")
def grade(
    attempt_id: int,
    answer_id: int,
    body: GradeIn,
    user: User = Depends(require_role(*MANAGERS)),
    db: DbSession = Depends(get_db),
) -> dict:
    answer = svc.grade_essay(
        db, user, attempt_id, answer_id, body.points, body.feedback
    )
    return {
        "id": answer.id,
        "points": answer.points_awarded,
        "feedback": answer.feedback,
        "graded_by": answer.graded_by_id,
    }
