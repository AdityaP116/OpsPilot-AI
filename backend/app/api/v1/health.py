"""Dependency health check endpoint."""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.database.session import check_database_connection
from app.schemas.common import DependencyHealthResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=DependencyHealthResponse,
    summary="Check application and database health",
)
def health_check_v1() -> JSONResponse:
    """Verify database connectivity and report dependency health."""
    settings = get_settings()
    db_ok = check_database_connection()

    if not db_ok:
        payload = DependencyHealthResponse(
            status="unhealthy",
            application=settings.app_name,
            version=settings.app_version,
            database="unavailable",
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    payload = DependencyHealthResponse(
        status="healthy",
        application=settings.app_name,
        version=settings.app_version,
        database="connected",
    )
    return JSONResponse(status_code=status.HTTP_200_OK, content=payload.model_dump())
