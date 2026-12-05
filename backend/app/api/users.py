"""Staff endpoints for creating student invites and disabling accounts."""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session as DbSession

from app.adapters.email import EmailSender, get_email_sender
from app.adapters.storage import FileStorage, get_file_storage
from app.config import cached_settings
from app.deps import csrf_protect, get_db, require_role
from app.models import User
from app.schemas import InviteStudentIn
from app.services import privacy as privacy_service
from app.services import rate_limit
from app.services import users as users_service

router = APIRouter(prefix="/users", dependencies=[Depends(csrf_protect)])

STAFF = ("instructor", "assistant", "admin")


@router.post("/invite", status_code=201)
def invite_student(
    body: InviteStudentIn,
    request: Request,
    caller: User = Depends(require_role(*STAFF)),
    db: DbSession = Depends(get_db),
    sender: EmailSender = Depends(get_email_sender),
) -> dict:
    """Create a student account and email them an invite link."""
    ip = request.client.host if request.client else "unknown"
    rate_limit.check_ip_limit(db, "invite", ip, rate_limit.INVITE_LIMIT_PER_IP)
    user = users_service.invite_student(
        db, caller, body.name, body.email, sender, cached_settings().app_base_url
    )
    return {"id": user.id, "email": user.email, "status": user.status}


@router.post("/{user_id}/resend-invite")
def resend_invite(
    user_id: int,
    caller: User = Depends(require_role(*STAFF)),
    db: DbSession = Depends(get_db),
    sender: EmailSender = Depends(get_email_sender),
) -> dict:
    """Send a fresh invite and cancel older ones for this user."""
    user = users_service.resend_invite(
        db, user_id, sender, cached_settings().app_base_url
    )
    return {"id": user.id, "status": user.status}


@router.post("/{user_id}/delete", status_code=204)
def delete_user_account(
    user_id: int,
    caller: User = Depends(require_role("admin")),
    db: DbSession = Depends(get_db),
    storage: FileStorage = Depends(get_file_storage),
) -> Response:
    """Delete a person's personal data and anonymise the account. Admins only."""
    privacy_service.delete_account(db, caller, user_id, storage)
    return Response(status_code=204)


@router.post("/{user_id}/disable", status_code=204)
def disable_user(
    user_id: int,
    caller: User = Depends(require_role("admin")),
    db: DbSession = Depends(get_db),
) -> Response:
    """Block login for an account and end its sessions."""
    users_service.set_account_status(db, user_id, "disabled")
    return Response(status_code=204)


@router.post("/{user_id}/enable", status_code=204)
def enable_user(
    user_id: int,
    caller: User = Depends(require_role("admin")),
    db: DbSession = Depends(get_db),
) -> Response:
    """Allow a disabled account to log in again."""
    users_service.set_account_status(db, user_id, "active")
    return Response(status_code=204)
