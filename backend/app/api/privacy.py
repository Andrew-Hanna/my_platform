"""Privacy endpoints: a person downloads their own data (H6.7). Deletion is in the users router."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session as DbSession

from app.deps import current_user as require_login
from app.deps import get_db
from app.models import User
from app.services import privacy as privacy_service

router = APIRouter(prefix="/me")


@router.get("/export")
def export_my_data(
    user: User = Depends(require_login), db: DbSession = Depends(get_db)
) -> JSONResponse:
    """Download everything the system holds about the logged-in person, as a JSON file."""
    data = privacy_service.export_user_data(db, user)
    return JSONResponse(
        content=data,
        headers={"Content-Disposition": 'attachment; filename="my-data.json"'},
    )
