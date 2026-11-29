"""Common shared Pydantic schemas."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Basic application health response."""

    status: str
    application: str
    version: str


class DependencyHealthResponse(BaseModel):
    """Detailed health response including database connectivity."""

    status: str
    application: str
    version: str
    database: str
