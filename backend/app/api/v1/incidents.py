"""Incident management API endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.dependencies.auth import verify_api_key
from app.dependencies.database import get_db
from app.models.incident import IncidentSeverity, IncidentStatus
from app.schemas.incident import (
    IncidentCreate,
    IncidentListResponse,
    IncidentResponse,
    IncidentUpdate,
)
from app.schemas.investigation import InvestigationResponse
from app.schemas.verification import VerificationRequest, VerificationResponse
from app.services.incident_service import IncidentService
from app.services.investigation_service import GeminiInvestigationService
from app.services.verification_service import VerificationService

router = APIRouter(prefix="/incidents", tags=["Incidents"])


@router.post(
    "",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new incident",
)
def create_incident(
    payload: IncidentCreate,
    db: Session = Depends(get_db),
) -> IncidentResponse:
    """Create a new incident."""
    service = IncidentService(db)
    incident = service.create_incident(payload)
    return IncidentResponse.model_validate(incident)


@router.get(
    "",
    response_model=IncidentListResponse,
    summary="List incidents with filtering and pagination",
)
def list_incidents(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    severity: IncidentSeverity | None = Query(default=None),
    status_filter: IncidentStatus | None = Query(default=None, alias="status"),
    service_name: str | None = Query(default=None, min_length=1, max_length=120),
    db: Session = Depends(get_db),
) -> IncidentListResponse:
    """List incidents ordered newest-first with optional filters."""
    service = IncidentService(db)
    items, total = service.list_incidents(
        skip=skip,
        limit=limit,
        severity=severity,
        status=status_filter,
        service_name=service_name,
    )
    return IncidentListResponse(
        items=[IncidentResponse.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/{incident_id}",
    response_model=IncidentResponse,
    summary="Retrieve a specific incident",
)
def get_incident(
    incident_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> IncidentResponse:
    """Retrieve an incident by UUID."""
    service = IncidentService(db)
    incident = service.get_incident(incident_id)
    return IncidentResponse.model_validate(incident)


@router.patch(
    "/{incident_id}",
    response_model=IncidentResponse,
    summary="Update permitted incident fields and status",
)
def update_incident(
    incident_id: uuid.UUID,
    payload: IncidentUpdate,
    db: Session = Depends(get_db),
) -> IncidentResponse:
    """Update an incident's permitted fields or status."""
    service = IncidentService(db)
    incident = service.update_incident_status(incident_id, payload)
    return IncidentResponse.model_validate(incident)


@router.post(
    "/{incident_id}/investigate",
    response_model=InvestigationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run AI root-cause investigation on an incident",
)
def investigate_incident(
    incident_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> InvestigationResponse:
    """Trigger Gemini AI root-cause analysis for an incident."""
    service = GeminiInvestigationService(db)
    investigation = service.investigate_incident(incident_id)
    return InvestigationResponse.model_validate(investigation)


@router.get(
    "/{incident_id}/investigations",
    response_model=list[InvestigationResponse],
    summary="List AI investigations for an incident",
)
def list_incident_investigations(
    incident_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[InvestigationResponse]:
    """Retrieve all AI investigations for a specific incident."""
    service = GeminiInvestigationService(db)
    investigations = service.list_investigations(incident_id)
    return [InvestigationResponse.model_validate(item) for item in investigations]


@router.post(
    "/{incident_id}/verify",
    response_model=VerificationResponse,
    dependencies=[Depends(verify_api_key)],
    summary="Verify post-remediation recovery using telemetry samples",
)
def verify_incident_recovery(
    incident_id: uuid.UUID,
    payload: VerificationRequest,
    db: Session = Depends(get_db),
) -> VerificationResponse:
    """Run deterministic regression verification and resolve or fail the incident."""
    service = VerificationService(db)
    return service.verify_recovery(incident_id, payload)
