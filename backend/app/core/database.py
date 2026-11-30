"""MongoDB client.

The client is created on first use so a liveness check can run when MongoDB
is down. Readiness is the request that actually pings the server. Indexes are
created on first use. There is no SQL migration.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC
from typing import Any

from app.core.config import get_settings
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)
_client: MongoClient[dict[str, Any]] | None = None
_indexes_ready = False
_transactions_available: bool | None = None
_transaction: ContextVar[Any] = ContextVar("mongo_transaction", default=None)


class AppCollection:
    """A collection that joins the current multi-document transaction.

    Callers use the normal PyMongo methods. When a unit of work is open, the
    session is added so the write commits or aborts with the other writes.
    """

    def __init__(self, collection: Collection[dict[str, Any]]) -> None:
        """Wrap one MongoDB collection.

        Args:
            collection: The underlying PyMongo collection.
        """
        self._collection = collection

    def __getattr__(self, name: str) -> Any:
        """Forward a method and attach the transaction session when one exists."""
        attribute = getattr(self._collection, name)
        if not callable(attribute):
            return attribute

        def call(*args: Any, **kwargs: Any) -> Any:
            """Run the collection method, adding the open transaction session."""
            session = _transaction.get()
            if session is not None and "session" not in kwargs:
                kwargs["session"] = session
            return attribute(*args, **kwargs)

        return call


class AppDatabase:
    """The SmartDocs database handle used by services."""

    def __init__(self, database: Database[dict[str, Any]]) -> None:
        """Store the PyMongo database.

        Args:
            database: Database selected by MONGODB_DATABASE.
        """
        self._database = database

    @property
    def client(self) -> MongoClient[dict[str, Any]]:
        """Return the underlying client, used to open a transaction."""
        return self._database.client

    def __getattr__(self, name: str) -> AppCollection:
        """Return a wrapped collection by its Python attribute name."""
        return AppCollection(self._database[name])

    def command(self, command: str) -> dict[str, Any]:
        """Run a database command such as ping.

        Args:
            command: Command name.

        Returns:
            The server reply.
        """
        return self._database.command(command)


def get_client() -> MongoClient[dict[str, Any]]:
    """Return the shared client, creating it on the first call.

    serverSelectionTimeoutMS keeps a down database from hanging readiness.
    """
    global _client
    if _client is None:
        _client = MongoClient(
            get_settings().mongodb_uri,
            serverSelectionTimeoutMS=3000,
            tz_aware=True,
            tzinfo=UTC,
            uuidRepresentation="standard",
        )
    return _client


def get_database() -> AppDatabase:
    """Return the application database and ensure indexes once."""
    global _indexes_ready
    database = AppDatabase(get_client()[get_settings().mongodb_database])
    if not _indexes_ready:
        ensure_indexes(database)
        _indexes_ready = True
    return database


def ensure_indexes(database: AppDatabase) -> None:
    """Create the unique indexes the financial rules rely on.

    Args:
        database: Application database. Existing indexes are left in place.
    """
    database.users.create_index("email", unique=True, name="uq_users_email")
    database.sessions.create_index("token_hash", unique=True, name="uq_sessions_token_hash")
    database.suppliers.create_index(
        "normalised_name", unique=True, name="uq_suppliers_normalised_name"
    )
    database.customers.create_index(
        "normalised_name", unique=True, name="uq_customers_normalised_name"
    )
    database.suppliers.create_index(
        "tax_registration_number",
        unique=True,
        name="uq_suppliers_tax_number",
        partialFilterExpression={"tax_registration_number": {"$type": "string"}},
    )
    database.purchase_orders.create_index(
        "po_reference", unique=True, name="uq_purchase_orders_reference"
    )
    database.invoices.create_index(
        [("supplier_id", 1), ("invoice_number_normalised", 1)],
        unique=True,
        name="uq_invoices_approved_identity",
        partialFilterExpression={
            "workflow_status": "APPROVED",
            "supplier_id": {"$type": "string"},
            "invoice_number_normalised": {"$gt": ""},
        },
    )
    database.extraction_results.create_index(
        "invoice_id",
        unique=True,
        name="uq_extraction_current",
        partialFilterExpression={"is_current": True},
    )
    database.invoices.create_index(
        [("uploaded_by", 1), ("created_at", -1)],
        name="ix_invoices_uploader_created",
    )
    database.invoice_documents.create_index(
        "storage_key", unique=True, name="uq_invoice_documents_storage_key"
    )
    database.invoice_documents.create_index(
        "invoice_id", unique=True, name="uq_invoice_documents_invoice"
    )
    database.invoice_documents.create_index("sha256", name="ix_invoice_documents_sha256")


def ping() -> bool:
    """Return whether MongoDB answered a ping.

    The exception text is not returned. It can contain the server address.
    """
    try:
        get_database().command("ping")
    except PyMongoError as exc:
        logger.warning("database ping failed", extra={"error_type": type(exc).__name__})
        return False
    return True


@contextmanager
def unit_of_work(database: AppDatabase) -> Iterator[None]:
    """Commit related writes together when the server is a replica set.

    A standalone MongoDB server cannot start a transaction. In that case the
    writes still run, in order, and a warning is logged.

    Args:
        database: Application database.
    """
    if not _can_use_transactions(database.client):
        yield
        return
    with database.client.start_session() as session:
        session.start_transaction()
        token = _transaction.set(session)
        try:
            yield
            session.commit_transaction()
        except Exception:
            session.abort_transaction()
            raise
        finally:
            _transaction.reset(token)


def _can_use_transactions(client: MongoClient[dict[str, Any]]) -> bool:
    """Return whether this server can commit a multi-document transaction.

    A standalone ``mongod`` accepts ``start_transaction`` and then rejects the
    first write. The hello reply is checked first so that case uses ordinary
    writes. records the limitation.

    Args:
        client: Connected MongoDB client.
    """
    global _transactions_available
    if _transactions_available is not None:
        return _transactions_available
    hello = client.admin.command("hello")
    available = "setName" in hello or hello.get("msg") == "isdbgrid"
    _transactions_available = available
    if not available:
        logger.warning("MongoDB transactions are unavailable; writes are sequential")
    return available


def reset_client() -> None:
    """Drop the cached client. Used by tests that change the database name."""
    global _client, _indexes_ready, _transactions_available
    if _client is not None:
        _client.close()
    _client = None
    _indexes_ready = False
    _transactions_available = None
