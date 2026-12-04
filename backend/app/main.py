"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.database.session import dispose_engine
from app.schemas.common import HealthResponse
from app.services.telemetry_poller import TelemetryPoller

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and shutdown lifecycle."""
    settings = get_settings()
    configure_logging(debug=settings.debug)
    logger.info("Starting %s v%s (%s)", settings.app_name, settings.app_version, settings.app_env)

    poller: TelemetryPoller | None = None
    if settings.telemetry_poll_enabled:
        poller = TelemetryPoller(
            targets=settings.parsed_telemetry_targets,
            interval_seconds=settings.telemetry_poll_interval_seconds,
            failure_threshold=settings.telemetry_failure_threshold,
            recovery_threshold=settings.telemetry_recovery_threshold,
        )
        await poller.start()

    yield

    if poller is not None:
        await poller.stop()
    logger.info("Shutting down %s", settings.app_name)
    dispose_engine()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="AI-powered autonomous on-call engineering platform backend.",
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url="/redoc" if settings.app_env != "production" else None,
        openapi_url="/openapi.json" if settings.app_env != "production" else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    register_exception_handlers(app, debug=settings.debug and settings.is_development)

    @app.get("/", tags=["Root"])
    def root() -> dict[str, str]:
        """Root endpoint with links to documentation and health check."""
        return {
            "application": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/health",
        }

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        """Return empty 204 for browser favicon requests."""
        return Response(status_code=204)

    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    def root_health() -> HealthResponse:
        """Basic application liveness endpoint."""
        return HealthResponse(
            status="healthy",
            application=settings.app_name,
            version=settings.app_version,
        )

    app.include_router(api_v1_router)

    return app


app = create_app()
