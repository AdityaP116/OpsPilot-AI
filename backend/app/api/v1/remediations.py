"""Remediation proposal API endpoints."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.dependencies.auth import verify_api_key
from app.dependencies.database import get_db
from app.schemas.remediation import RemediationRequest, RemediationResponse
from app.services.patch_validation_service import PatchValidationService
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
    "/remediations/{proposal_id}/approve",
    response_model=RemediationResponse,
    dependencies=[Depends(verify_api_key)],
    summary="Approve a remediation proposal for shipping",
)
def approve_remediation(
    proposal_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> RemediationResponse:
    """Mark a remediation proposal as APPROVED."""
    service = RemediationService(db)
    proposal = service.approve_remediation(proposal_id)
    return RemediationResponse.model_validate(proposal)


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


@router.post(
    "/remediations/{proposal_id}/validate",
    response_model=RemediationResponse,
    dependencies=[Depends(verify_api_key)],
    summary="Validate a remediation proposal in an isolated temporary copy",
)
def validate_remediation(
    proposal_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> RemediationResponse:
    """Apply patch in a temporary copy and run fixed payment_api tests."""
    service = PatchValidationService(db)
    proposal = service.validate_proposal(proposal_id)
    return RemediationResponse.model_validate(proposal)


@router.post(
    "/remediations/{proposal_id}/mark-applied",
    response_model=RemediationResponse,
    dependencies=[Depends(verify_api_key)],
    summary="Mark a remediation as applied and move incident to VERIFYING",
)
def mark_remediation_applied(
    proposal_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> RemediationResponse:
    """Signal that a fix has been applied so verification can run."""
    service = RemediationService(db)
    proposal = service.mark_applied(proposal_id)
    return RemediationResponse.model_validate(proposal)
