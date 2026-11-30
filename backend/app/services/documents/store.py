"""Store invoice bytes under a generated key.

The key is a UUID. A filename from the upload is never joined onto the
storage directory, so a path-like name cannot write outside that directory.
"""

from __future__ import annotations

import logging
from pathlib import Path
from uuid import UUID

logger = logging.getLogger(__name__)


class DocumentStoreError(Exception):
    """Private storage could not be read or written.

    The message is for the server log. Callers replace it with a generic
    client error so the directory path is not returned.
    """


def assert_private_storage(path: Path) -> Path:
    """Refuse a storage directory that sits inside a synced OneDrive folder.

    Args:
        path: Configured `STORAGE_PATH`.

    Returns:
        The same path when it is outside OneDrive.

    Raises:
        DocumentStoreError: The path contains OneDrive.
    """
    if "onedrive" in str(path).casefold():
        raise DocumentStoreError("storage directory is inside a synced folder")
    return path


def write_document(root: Path, key: str, data: bytes) -> None:
    """Write invoice bytes to `root / key`, replacing a partial file on success.

    Args:
        root: Private document directory.
        key: Generated UUID storage key.
        data: Exact bytes that were inspected and hashed.

    Raises:
        DocumentStoreError: The key is not a UUID, or the directory cannot be written.
    """
    destination = _destination(root, key)
    temporary = destination.with_name(f".{destination.name}.partial")
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_bytes(data)
        temporary.replace(destination)
    except OSError as exc:
        logger.warning("document write failed", extra={"error_type": type(exc).__name__})
        raise DocumentStoreError("document write failed") from exc
    finally:
        if temporary.exists():
            temporary.unlink(missing_ok=True)


def read_document(root: Path, key: str) -> bytes:
    """Read one stored invoice.

    Args:
        root: Private document directory.
        key: Storage key taken from the invoice document record.

    Returns:
        The stored bytes.

    Raises:
        DocumentStoreError: The key is unsafe or the file is not present.
    """
    destination = _destination(root, key)
    try:
        return destination.read_bytes()
    except OSError as exc:
        logger.warning("document read failed", extra={"error_type": type(exc).__name__})
        raise DocumentStoreError("document read failed") from exc


def delete_document(root: Path, key: str) -> None:
    """Remove a file after the database insert failed.

    Args:
        root: Private document directory.
        key: Storage key that was just written.
    """
    try:
        _destination(root, key).unlink(missing_ok=True)
    except (DocumentStoreError, OSError) as exc:
        logger.warning("document cleanup failed", extra={"error_type": type(exc).__name__})


def _destination(root: Path, key: str) -> Path:
    """Resolve a storage key and refuse anything that leaves the root."""
    try:
        UUID(key)
    except ValueError as exc:
        raise DocumentStoreError("storage key is not a UUID") from exc
    root_resolved = root.resolve()
    destination = (root_resolved / key).resolve()
    if destination.parent != root_resolved:
        raise DocumentStoreError("storage key escapes the document directory")
    return destination
