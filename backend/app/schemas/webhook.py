"""Pydantic v2 schemas for external alert webhook ingestion."""

from datetime import datetime, timezone
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.incident import IncidentSeverity


class IncidentWebhookPayload(BaseModel):
    """External monitoring alert payload for incident ingestion."""

    model_config = ConfigDict(extra="forbid")

    incident_number: str | None = Field(default=None, min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    service_name: str = Field(..., min_length=1, max_length=120)
    severity: IncidentSeverity = IncidentSeverity.MEDIUM
    source: str = Field(default="webhook", min_length=1, max_length=100)
    error_rate: Decimal | None = Field(default=None, ge=0)
    affected_requests: int | None = Field(default=None, ge=0)
    started_at: datetime | None = None
    detected_at: datetime | None = None

    def resolved_timestamps(self) -> tuple[datetime, datetime]:
        """Return timezone-aware started_at and detected_at defaults."""
        now = datetime.now(timezone.utc)
        return self.started_at or now, self.detected_at or now
