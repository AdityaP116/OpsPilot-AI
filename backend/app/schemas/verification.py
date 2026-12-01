"""Pydantic v2 schemas for post-remediation regression verification."""

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.incident import IncidentStatus
from app.schemas.detection import TelemetrySample


class VerificationRequest(BaseModel):
    """Post-remediation telemetry samples to verify recovery."""

    model_config = ConfigDict(extra="forbid")

    samples: list[TelemetrySample] = Field(..., min_length=1)
    error_rate_threshold_percent: float = Field(default=5.0, ge=0.0, le=100.0)
    latency_threshold_ms: float = Field(default=1000.0, ge=0.0)
    required_consecutive_passes: int = Field(default=1, ge=1, le=10)


class VerificationResponse(BaseModel):
    """Result of deterministic post-remediation verification."""

    incident_id: uuid.UUID
    verified: bool
    incident_status: IncidentStatus
    sample_count: int
    error_rate_percent: float
    avg_latency_ms: float
