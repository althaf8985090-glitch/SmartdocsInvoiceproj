"""Collects version 1 routers."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import auth, health, invoices, office, parties, purchase_orders, review, users

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(invoices.router)
api_router.include_router(review.router)
api_router.include_router(office.router)
api_router.include_router(purchase_orders.router)
api_router.include_router(parties.router)
