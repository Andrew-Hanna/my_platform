"""FastAPI application entry point. Routers are attached here; business logic lives in services."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import admin as admin_api
from app.api import auth as auth_api
from app.api import booklets as booklets_api
from app.api import catalog as catalog_api
from app.api import categories as categories_api
from app.api import courses as courses_api
from app.api import learning as learning_api
from app.api import live as live_api
from app.api import quizzes as quizzes_api
from app.api import reports as reports_api
from app.api import users as users_api
from app.api.health import router as health_router
from app.errors import DomainError

app = FastAPI(title="LMS API")
app.include_router(health_router)
app.include_router(auth_api.router)
app.include_router(users_api.router)
app.include_router(categories_api.router)
app.include_router(courses_api.router)
app.include_router(catalog_api.router)
app.include_router(live_api.router)
app.include_router(booklets_api.router)
app.include_router(quizzes_api.router)
app.include_router(learning_api.router)
app.include_router(reports_api.router)
app.include_router(admin_api.router)


@app.exception_handler(DomainError)
def domain_error_handler(request: Request, error: DomainError) -> JSONResponse:
    """Turn a rule violation into a JSON error with the right status code."""
    return JSONResponse(status_code=error.status_code, content={"detail": error.detail})
