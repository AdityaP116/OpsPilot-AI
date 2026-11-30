"""Webhook ingestion endpoints for external monitoring alerts."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.dependencies.auth import verify_api_key
from app.dependencies.database import get_db
from app.schemas.incident import IncidentCreate, IncidentResponse
from app.schemas.webhook import IncidentWebhookPayload
from app.services.incident_service import IncidentService

router = APIRouter(prefix="/webhooks", tags=["Webhooks"], dependencies=[Depends(verify_api_key)])


@router.post(
    "/incidents",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest an external monitoring alert as an incident",
)
def ingest_incident_webhook(
    payload: IncidentWebhookPayload,
    db: Session = Depends(get_db),
) -> IncidentResponse:
    """Convert an external alert webhook into an Incident record."""
    started_at, detected_at = payload.resolved_timestamps()
    incident_number = payload.incident_number or f"INC-{uuid.uuid4().hex[:8].upper()}"

    create_payload = IncidentCreate(
        incident_number=incident_number,
        title=payload.title,
        description=payload.description,
        service_name=payload.service_name,
        severity=payload.severity,
        source=payload.source,
        error_rate=payload.error_rate,
        affected_requests=payload.affected_requests,
        started_at=started_at,
        detected_at=detected_at,
    )
    service = IncidentService(db)
    incident = service.create_incident(create_payload)
    return IncidentResponse.model_validate(incident)
