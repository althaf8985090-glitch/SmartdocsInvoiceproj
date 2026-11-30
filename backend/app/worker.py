"""Worker process entry point.

The process claims queued jobs one at a time. It uses Gemini, or the mock
provider in a test. A failed call is not sent to another model.
"""

from __future__ import annotations

import logging
import signal
import threading

from app.core.config import get_settings
from app.core.database import get_database, ping
from app.core.logging import configure_logging
from app.services.extraction.jobs import process_next_job

logger = logging.getLogger(__name__)


def main() -> None:
    """Claim queued jobs until the process is asked to stop.

    A database failure exits with status 1 so the supervisor can restart the
    process. A stop signal exits with status 0. One bad job is recorded and
    the loop continues.
    """
    settings = get_settings()
    configure_logging(settings.log_level)
    if not ping():
        logger.error("worker could not reach MongoDB; invoice jobs were not claimed")
        raise SystemExit(1)

    logger.info("worker connected", extra={"provider": settings.ai_provider})
    stop = threading.Event()

    def request_stop(signum: int, _frame: object) -> None:
        """Ask the wait loop to exit when the process is signalled."""
        logger.info("worker stop requested", extra={"signal": signum})
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    while not stop.is_set():
        try:
            worked = process_next_job(get_database(), settings)
        except Exception:
            logger.exception("worker could not finish a job")
            worked = True
        stop.wait(0 if worked else 2)


if __name__ == "__main__":
    main()
