"""Per-request correlation id.

Audit rows and diagnostic logs share this value so an operator can connect a
financial history entry to the API call that caused it.
"""

from __future__ import annotations

from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="")
