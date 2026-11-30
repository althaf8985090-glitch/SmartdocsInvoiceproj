"""Liveness and readiness routes.

Liveness answers whether the process can serve HTTP. Readiness answers whether
MongoDB accepted a ping. A database outage is a 503, not a crash, and the
response does not include the driver error.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.database import ping
from app.schemas.health import HealthResponse, ReadyResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Report that the API process is running."""
    return HealthResponse(status="ok", service="smartdocs-api")


@router.get("/ready", response_model=ReadyResponse)
def ready() -> JSONResponse:
    """Report whether MongoDB can be pinged.

    The exception text is logged as an error type only. Driver messages often
    contain the database address.
    """
    if ping():
        body = ReadyResponse(status="ok", database="ok")
        return JSONResponse(status_code=200, content=body.model_dump())
    body = ReadyResponse(status="unavailable", database="unavailable")
    return JSONResponse(status_code=503, content=body.model_dump())
