"""Pydantic v2 schemas for RemediationProposal APIs."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.remediation import RemediationStatus


class RemediationRequest(BaseModel):
    """Request payload for generating a code-fix proposal."""

    model_config = ConfigDict(extra="forbid")

    target_file: str = Field(..., min_length=1, max_length=255)


class RemediationResponse(BaseModel):
    """Schema for returning a remediation proposal."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    investigation_id: uuid.UUID | None
    target_file: str
    patch_diff: str
    explanation: str
    model_name: str
    status: RemediationStatus
    pr_url: str | None = None
    pr_number: int | None = None
    branch_name: str | None = None
    validation_result: dict | None = None
    validated_at: datetime | None = None
    created_at: datetime
