"""Remediation proposal API endpoints."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.dependencies.auth import verify_api_key
from app.dependencies.database import get_db
from app.schemas.remediation import RemediationRequest, RemediationResponse
from app.services.remediation_service import RemediationService

router = APIRouter(tags=["Remediations"])


@router.post(
    "/incidents/{incident_id}/remediate",
    response_model=RemediationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_api_key)],
    summary="Generate a safe code-fix proposal for an incident",
)
def propose_remediation(
    incident_id: uuid.UUID,
    payload: RemediationRequest,
    db: Session = Depends(get_db),
) -> RemediationResponse:
    """Generate and persist a diff-bounded code-fix proposal."""
    service = RemediationService(db)
    proposal = service.propose_remediation(incident_id, payload.target_file)
    return RemediationResponse.model_validate(proposal)


@router.get(
    "/incidents/{incident_id}/remediations",
    response_model=list[RemediationResponse],
    summary="List remediation proposals for an incident",
)
def list_remediations(
    incident_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> list[RemediationResponse]:
    """Retrieve all remediation proposals for an incident."""
    service = RemediationService(db)
    proposals = service.list_remediations(incident_id)
    return [RemediationResponse.model_validate(p) for p in proposals]


@router.post(
    "/remediations/{proposal_id}/ship",
    response_model=RemediationResponse,
    dependencies=[Depends(verify_api_key)],
    summary="Ship a remediation proposal as a GitHub Pull Request",
)
def ship_remediation(
    proposal_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> RemediationResponse:
    """Open a GitHub Pull Request for an existing remediation proposal."""
    service = RemediationService(db)
    proposal = service.ship_remediation(proposal_id)
    return RemediationResponse.model_validate(proposal)
