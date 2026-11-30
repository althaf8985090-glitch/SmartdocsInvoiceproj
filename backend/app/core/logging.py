"""Structured application logs.

These logs are diagnostic. They are not the financial audit trail. Exception
details stay here and are not copied into API responses.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from app.core.request_context import request_id_var


class RequestIdFilter(logging.Filter):
    """Attach the current request id to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Add request_id and keep the record."""
        record.request_id = request_id_var.get("")
        return True


class JsonFormatter(logging.Formatter):
    """Format log records as one JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        """Return a JSON line without the request body or a database URL."""
        payload: dict[str, object] = {
            "time": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = getattr(record, "request_id", "")
        if request_id:
            payload["request_id"] = request_id
        if record.exc_info and record.exc_info[0] is not None:
            payload["error_type"] = record.exc_info[0].__name__
        return json.dumps(payload, default=str)


def configure_logging(level_name: str) -> None:
    """Configure the root logger once for this process.

    Args:
        level_name: A standard level name such as INFO. Unknown names fall back
            to INFO so a typo cannot silence the process.
    """
    level = getattr(logging, level_name.upper(), logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RequestIdFilter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
