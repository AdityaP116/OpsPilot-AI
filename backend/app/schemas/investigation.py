"""Pydantic v2 schemas for Investigation APIs."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class InvestigationResponse(BaseModel):
    """Schema for returning an AI investigation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    model_name: str
    root_cause_summary: str
    suggested_remediation: str
    confidence_score: float | None
    created_at: datetime
