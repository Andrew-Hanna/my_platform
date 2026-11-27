"""Request bodies for the account endpoints. Field checks here are shape checks only; rules live in services."""

from pydantic import BaseModel, ConfigDict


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
