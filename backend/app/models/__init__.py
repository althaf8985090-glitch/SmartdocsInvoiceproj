"""Document shapes for SmartDocs.

These are ordinary Python values. PyMongo reads and writes the collections.
"""

from app.models.audit import AuditLog, SystemSetting
from app.models.identity import LoginAttempt, User, UserSession
from app.models.purchase_orders import PurchaseOrder
from app.models.suppliers import Supplier, SupplierAlias

__all__ = [
    "AuditLog",
    "LoginAttempt",
    "PurchaseOrder",
    "Supplier",
    "SupplierAlias",
    "SystemSetting",
    "User",
    "UserSession",
]
