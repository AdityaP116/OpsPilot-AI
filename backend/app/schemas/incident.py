"""Pydantic v2 schemas for Incident APIs."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.incident import IncidentSeverity, IncidentStatus


class IncidentCreate(BaseModel):
    """Schema for creating a new incident."""

    model_config = ConfigDict(extra="forbid")

    incident_number: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    service_name: str = Field(..., min_length=1, max_length=120)
    severity: IncidentSeverity
    source: str = Field(..., min_length=1, max_length=100)
    error_rate: Decimal | None = Field(default=None, ge=0)
    affected_requests: int | None = Field(default=None, ge=0)
    started_at: datetime
    detected_at: datetime


class IncidentUpdate(BaseModel):
    """Schema for updating permitted incident fields and status."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    severity: IncidentSeverity | None = None
    status: IncidentStatus | None = None
    error_rate: Decimal | None = Field(default=None, ge=0)
    affected_requests: int | None = Field(default=None, ge=0)


class IncidentResponse(BaseModel):
    """Schema for returning a single incident."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_number: str
    title: str
    description: str | None
    service_name: str
    severity: IncidentSeverity
    status: IncidentStatus
    source: str
    error_rate: Decimal | None
    affected_requests: int | None
    started_at: datetime
    detected_at: datetime
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class IncidentListResponse(BaseModel):
    """Paginated list of incidents."""

    items: list[IncidentResponse]
    total: int
    skip: int
    limit: int
