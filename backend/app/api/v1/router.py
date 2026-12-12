"""API v1 router aggregator."""

from fastapi import APIRouter

from app.api.v1 import analytics, auth, deliveries, endpoints, events, ingest, workspaces

api_v1_router = APIRouter()
api_v1_router.include_router(auth.router)
api_v1_router.include_router(workspaces.router)
api_v1_router.include_router(endpoints.router)
api_v1_router.include_router(ingest.router)
api_v1_router.include_router(events.router)
api_v1_router.include_router(deliveries.router)
api_v1_router.include_router(analytics.router)
