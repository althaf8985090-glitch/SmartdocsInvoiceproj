"""Keep PDFium on one thread at a time.

Upload checks and page images run on the API thread pool. PDFium is not safe
to call from two threads at once. Overlapping calls were rejecting a readable
PDF as corrupt, and they crashed the API process.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock

_LOCK = Lock()


@contextmanager
def pdfium_call() -> Iterator[None]:
    """Hold the process-wide PDFium lock for one open, count, or render."""
    with _LOCK:
        yield
