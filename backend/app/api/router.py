"""Versioned API route registration."""

from fastapi import APIRouter

from app.api.routes.alerts import router as alerts_router
from app.api.routes.health import router as health_router
from app.api.routes.incidents import router as incidents_router
from app.api.routes.investigations import router as investigations_router
from app.api.routes.reports import router as reports_router

API_VERSION = "v1"
router = APIRouter(prefix=f"/api/{API_VERSION}")
router.include_router(health_router)
router.include_router(incidents_router)
router.include_router(investigations_router)
router.include_router(alerts_router)
router.include_router(reports_router)
