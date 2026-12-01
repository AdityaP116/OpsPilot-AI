"""Incident management API endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.dependencies.auth import verify_api_key
from app.dependencies.database import get_db
from app.models.incident import IncidentSeverity, IncidentStatus
from app.repositories.incident_evidence_repository import IncidentEvidenceRepository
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
from app.services.log_ingestion_service import LogIngestionService
from app.services.postmortem_service import PostmortemService
from app.services.tool_investigator import ToolInvestigatorService
from app.services.verification_service import VerificationService

router = APIRouter(prefix="/incidents", tags=["Incidents"], dependencies=[Depends(verify_api_key)])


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


@router.get(
    "/{incident_id}/evidence",
    summary="List telemetry and log evidence for an incident",
)
def list_incident_evidence(
    incident_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    """Retrieve all persisted evidence records for a specific incident."""
    IncidentService(db).get_incident(incident_id)
    items = IncidentEvidenceRepository(db).list_by_incident(incident_id)
    return [
        {
            "id": str(e.id),
            "incident_id": str(e.incident_id),
            "service_name": e.service_name,
            "sample_count": e.sample_count,
            "error_rate_percent": e.error_rate_percent,
            "avg_latency_ms": e.avg_latency_ms,
            "telemetry_snapshot": e.telemetry_snapshot,
            "created_at": e.created_at.isoformat(),
        }
        for e in items
    ]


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


@router.post(
    "/{incident_id}/ingest-logs",
    dependencies=[Depends(verify_api_key)],
    summary="Pull bounded structured logs from a monitored service into IncidentEvidence",
)
def ingest_incident_logs(
    incident_id: uuid.UUID,
    logs_url: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Pull bounded structured logs and persist as IncidentEvidence."""
    service = LogIngestionService(db)
    ev = service.ingest_for_incident(incident_id, logs_url)
    return {"evidence_id": str(ev.id), "log_count": ev.sample_count}


@router.post(
    "/{incident_id}/investigate-tools",
    response_model=InvestigationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_api_key)],
    summary="Run bounded read-only tool-calling investigation",
)
def investigate_incident_with_tools(
    incident_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> InvestigationResponse:
    """Run ToolInvestigatorService with citation verification."""
    service = ToolInvestigatorService(db)
    inv = service.investigate(incident_id)
    return InvestigationResponse.model_validate(inv)


@router.get(
    "/{incident_id}/postmortem",
    summary="Get or generate postmortem markdown for a resolved incident",
)
def get_postmortem(
    incident_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Return stored postmortem or generate one for a RESOLVED incident."""
    pm = PostmortemService(db).get_or_generate(incident_id, regenerate=False)
    return {
        "id": str(pm.id),
        "incident_id": str(pm.incident_id),
        "markdown": pm.markdown,
        "generated_at": pm.generated_at.isoformat(),
    }


@router.post(
    "/{incident_id}/postmortem/regenerate",
    dependencies=[Depends(verify_api_key)],
    summary="Regenerate postmortem markdown for a resolved incident",
)
def regenerate_postmortem(
    incident_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Regenerate postmortem markdown for a RESOLVED incident."""
    pm = PostmortemService(db).get_or_generate(incident_id, regenerate=True)
    return {
        "id": str(pm.id),
        "incident_id": str(pm.incident_id),
        "markdown": pm.markdown,
        "generated_at": pm.generated_at.isoformat(),
    }
