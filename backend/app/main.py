"""FastAPI application entry point. Routers are attached here; business logic lives in services."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import admin as admin_api
from app.api import auth as auth_api
from app.api import booklets as booklets_api
from app.api import catalog as catalog_api
from app.api import categories as categories_api
from app.api import courses as courses_api
from app.api import learning as learning_api
from app.api import live as live_api
from app.api import privacy as privacy_api
from app.api import quizzes as quizzes_api
from app.api import reports as reports_api
from app.api import users as users_api
from app.api.health import router as health_router
from app.config import cached_settings
from app.error_tracking import configure_error_tracking
from app.errors import DomainError
from app.http_security import (
    CORS_HEADERS,
    CORS_METHODS,
    add_security_headers,
    cors_origins,
)

configure_error_tracking(cached_settings())
app = FastAPI(title="LMS API")
app.middleware("http")(add_security_headers)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(cached_settings()),
    allow_credentials=True,
    allow_methods=CORS_METHODS,
    allow_headers=CORS_HEADERS,
)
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
app.include_router(privacy_api.router)


@app.exception_handler(DomainError)
def domain_error_handler(request: Request, error: DomainError) -> JSONResponse:
    """Turn a rule violation into a JSON error with the right status code."""
    return JSONResponse(status_code=error.status_code, content={"detail": error.detail})
