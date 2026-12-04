"""Admin endpoints: user list, role changes, platform settings, and the overview."""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session as DbSession

from app.deps import csrf_protect, get_db, require_role
from app.models import User
from app.services import admin as admin_svc

router = APIRouter(prefix="/admin", dependencies=[Depends(csrf_protect)])
ADMIN = require_role("admin")


class RoleIn(BaseModel):
    role: Literal["student", "assistant", "instructor", "admin"]


class SettingsIn(BaseModel):
    recording_access_days: int
    invite_days: int


@router.get("/users")
def list_users(
    q: str | None = Query(default=None, max_length=200),
    role: str | None = Query(default=None, max_length=20),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    caller: User = Depends(ADMIN),
    db: DbSession = Depends(get_db),
) -> dict:
    return admin_svc.list_users(db, q, role, page, page_size)


@router.patch("/users/{user_id}/role")
def change_role(
    user_id: int,
    body: RoleIn,
    caller: User = Depends(ADMIN),
    db: DbSession = Depends(get_db),
) -> dict:
    user = admin_svc.change_role(db, caller, user_id, body.role)
    return {"id": user.id, "role": user.role}


@router.get("/settings")
def get_settings(
    caller: User = Depends(ADMIN), db: DbSession = Depends(get_db)
) -> dict:
    return admin_svc.get_settings(db)


@router.put("/settings")
def put_settings(
    body: SettingsIn,
    caller: User = Depends(ADMIN),
    db: DbSession = Depends(get_db),
) -> dict:
    return admin_svc.update_settings(db, caller, body.model_dump())


@router.get("/courses")
def list_courses(
    caller: User = Depends(ADMIN), db: DbSession = Depends(get_db)
) -> dict:
    return {"items": admin_svc.list_courses(db)}


@router.get("/audit-log")
def audit_log(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    caller: User = Depends(ADMIN),
    db: DbSession = Depends(get_db),
) -> dict:
    return admin_svc.list_audit(db, page, page_size)


@router.get("/overview")
def overview(caller: User = Depends(ADMIN), db: DbSession = Depends(get_db)) -> dict:
    return admin_svc.overview(db)
