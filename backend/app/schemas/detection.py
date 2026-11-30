"""Pydantic v2 schemas for deterministic incident detection."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TelemetrySample(BaseModel):
    """Single telemetry sample from a monitored service."""

    timestamp: datetime
    status_code: int = Field(..., ge=100, le=599)
    latency_ms: float = Field(..., ge=0.0)
    trace_id: str | None = None
    path: str = "/"


class DetectionEvaluateRequest(BaseModel):
    """Request payload for evaluating a rolling window of telemetry."""

    model_config = ConfigDict(extra="forbid")

    service_name: str = Field(..., min_length=1, max_length=120)
    samples: list[TelemetrySample] = Field(default_factory=list)
    window_seconds: int = Field(default=300, ge=10, le=3600)
    min_samples: int = Field(default=5, ge=1)
    error_rate_threshold_percent: float = Field(default=10.0, ge=0.0, le=100.0)
    latency_threshold_ms: float = Field(default=1000.0, ge=0.0)
    auto_investigate: bool = True


class DetectionEvaluateResponse(BaseModel):
    """Result of deterministic incident detection evaluation."""

    service_name: str
    action: str  # "incident_created" | "suppressed_duplicate" | "recovered" | "healthy" | "insufficient_samples"
    incident_id: uuid.UUID | None = None
    investigation_id: uuid.UUID | None = None
    investigation_status: str | None = None
    sample_count: int
    error_rate_percent: float
    avg_latency_ms: float
