"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import demo, detection, health, incidents, remediations, webhooks

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(incidents.router)
api_v1_router.include_router(remediations.router)
api_v1_router.include_router(webhooks.router)
api_v1_router.include_router(detection.router)
api_v1_router.include_router(demo.router)
