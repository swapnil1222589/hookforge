"""FastAPI application entrypoint for HookForge."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.middleware.rate_limit import SecurityAndRateLimitMiddleware

settings = get_settings() 


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    yield
 

def create_app() -> FastAPI: 
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.APP_NAME, 
        version=settings.APP_VERSION,
        description="HookForge — Receive. Inspect. Verify. Retry. Replay.",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(SecurityAndRateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True, 
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"], 
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-API-Key"],
    )

    app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)

    @app.get("/health/live", tags=["health"])
    async def health_live() -> dict[str, str]:
        return {"status": "alive", "service": settings.APP_NAME}

    @app.get("/health/ready", tags=["health"])
    async def health_ready() -> dict[str, str]:
        return {"status": "ready", "service": settings.APP_NAME}

    return app


app = create_app()
