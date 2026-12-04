"""Request bodies for the account endpoints. Field checks here are shape checks only; rules live in services."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    email: str
    password: str


class AcceptInviteIn(BaseModel):
    token: str
    password: str


class ForgotPasswordIn(BaseModel):
    email: str


class ResetPasswordIn(BaseModel):
    token: str
    password: str


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


class InviteStudentIn(BaseModel):
    name: str
    email: str


class CategoryIn(BaseModel):
    name: str


class CategoryRename(BaseModel):
    name: str


class CourseIn(BaseModel):
    title: str
    short_description: str = ""
    description: str = ""
    category_id: int | None = None
    level: str | None = None


class CoursePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = None
    short_description: str | None = None
    description: str | None = None
    category_id: int | None = None
    level: str | None = None
    access_days: int | None = None


class StaffIn(BaseModel):
    user_id: int


class SectionIn(BaseModel):
    title: str


class OrderIn(BaseModel):
    section_ids: list[int] = []
    lesson_ids: list[int] = []


class LessonIn(BaseModel):
    title: str
    content_type: str
    body: str | None = None
    is_required: bool = True


class LessonPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = None
    body: str | None = None
    is_required: bool | None = None


class SessionIn(BaseModel):
    title: str
    starts_at: datetime
    ends_at: datetime
    join_url: str | None = None
    recording_url: str | None = None
    access_days: int | None = Field(default=None, ge=1, le=365)


class SessionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    join_url: str | None = None
    recording_url: str | None = None
    access_days: int | None = Field(default=None, ge=1, le=365)
    notes: str | None = None


class JoinLinkIn(BaseModel):
    join_url: str


class GrantIn(BaseModel):
    user_id: int
    reason: str


class CheckinIn(BaseModel):
    code: str


class AttendanceIn(BaseModel):
    user_id: int


class BookletIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)


class BookletUnitIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    position: int = Field(ge=1, le=1000)


class BookletStaffIn(BaseModel):
    user_id: int


class BookletGrantIn(BaseModel):
    user_id: int
    reason: str = "manual"


class QuizIn(BaseModel):
    pass_percent: int = Field(default=60, ge=0, le=100)
    max_attempts: int | None = Field(default=None, ge=1)
    show_answers: bool = False
    time_limit_minutes: int | None = Field(default=None, ge=1)


class OptionIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    is_correct: bool = False


class QuestionIn(BaseModel):
    text: str = Field(min_length=1)
    type: str
    points: int = Field(ge=1, le=100)
    options: list[OptionIn] = []


class AnswerItem(BaseModel):
    question_id: int
    option_ids: list[int] = []
    text: str | None = None


class AnswersIn(BaseModel):
    answers: list[AnswerItem]


class GradeIn(BaseModel):
    points: int
    feedback: str = ""
