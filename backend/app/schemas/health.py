"""Response models for process health.

These payloads deliberately omit versions of libraries, file paths, and the
database address.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Liveness result. It does not check MongoDB."""

    status: Literal["ok"]
    service: str = Field(examples=["smartdocs-api"])


class ReadyResponse(BaseModel):
    """Readiness result for the API and its database."""

    status: Literal["ok", "unavailable"]
    database: Literal["ok", "unavailable"]
