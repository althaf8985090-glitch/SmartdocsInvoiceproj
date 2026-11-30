"""SmartDocs API application factory."""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from app import __version__
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.request_context import request_id_var
from app.services.errors import AppError

logger = logging.getLogger(__name__)
_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def create_app() -> FastAPI:
    """Build the HTTP application.

    Importing this module constructs the process app. Settings are read once.
    The database is not contacted until a route asks for it.
    """
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.storage_path_is_synced:
        logger.warning("STORAGE_PATH is inside OneDrive. Use a directory that is not synced.")

    app = FastAPI(
        title="SmartDocs",
        version=__version__,
        summary="Invoice review and approval for a council accounts team.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
    )
    app.middleware("http")(request_context)
    app.include_router(api_router, prefix="/api/v1")
    app.exception_handler(AppError)(app_error)
    app.exception_handler(Exception)(unhandled_error)
    return app


async def request_context(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Assign a correlation id and set safe response headers.

    A client-supplied id is kept only when it is a short token. That stops a
    caller from putting an invoice number or a sentence into the log line.
    """
    supplied = request.headers.get("X-Request-ID", "")
    request_id = supplied if _REQUEST_ID.fullmatch(supplied) else uuid4().hex
    token = request_id_var.set(request_id)
    try:
        response = await call_next(request)
    finally:
        request_id_var.reset(token)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


async def app_error(request: Request, exc: AppError) -> JSONResponse:
    """Return a stable error body for a known authentication or account failure.

    Args:
        request: Request that failed. The path is not copied into the body.
        exc: Failure raised by a service or a dependency.

    Returns:
        JSON with a code and a sentence. The password and the database are absent.
    """
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
        headers={"X-Request-ID": request_id_var.get("")},
    )


async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    """Return a generic failure and keep the traceback in the server log.

    FastAPI handles HTTPException before this function. This path is for
    unexpected defects only.
    """
    logger.exception(
        "unhandled API error", extra={"path": request.url.path, "error_type": type(exc).__name__}
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "internal_error",
                "message": "The request could not be completed.",
            }
        },
        headers={"X-Request-ID": request_id_var.get("")},
    )


app = create_app()
