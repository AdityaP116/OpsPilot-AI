"""Deterministic post-remediation regression verification service."""

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.incident import IncidentStatus
from app.models.incident_evidence import IncidentEvidence
from app.repositories.incident_evidence_repository import IncidentEvidenceRepository
from app.schemas.incident import IncidentUpdate
from app.schemas.verification import VerificationRequest, VerificationResponse
from app.services.incident_service import IncidentService


class VerificationService:
    """Verifies that a remediated incident has actually recovered."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.incident_service = IncidentService(db)
        self.evidence_repo = IncidentEvidenceRepository(db)

    def verify_recovery(
        self, incident_id: uuid.UUID, payload: VerificationRequest
    ) -> VerificationResponse:
        """Evaluate post-fix telemetry and transition incident to RESOLVED or FAILED."""
        incident = self.incident_service.get_incident(incident_id)

        sample_count = len(payload.samples)
        error_count = sum(1 for s in payload.samples if s.status_code >= 500)
        error_rate_percent = (error_count / sample_count) * 100.0
        avg_latency_ms = sum(s.latency_ms for s in payload.samples) / sample_count

        passed = (
            error_rate_percent < payload.error_rate_threshold_percent
            and avg_latency_ms < payload.latency_threshold_ms
        )

        # Ensure incident is in a state that can transition to RESOLVED/FAILED
        if incident.status == IncidentStatus.DIAGNOSED and passed:
            target_status = IncidentStatus.RESOLVED
        elif incident.status == IncidentStatus.DIAGNOSED and not passed:
            target_status = IncidentStatus.FAILED
        elif passed:
            target_status = IncidentStatus.RESOLVED
        else:
            target_status = IncidentStatus.FAILED

        updated = self.incident_service.update_incident_status(
            incident.id, IncidentUpdate(status=target_status)
        )

        self.evidence_repo.create_evidence(
            IncidentEvidence(
                incident_id=incident.id,
                service_name=incident.service_name,
                sample_count=sample_count,
                error_rate_percent=round(error_rate_percent, 4),
                avg_latency_ms=round(avg_latency_ms, 2),
                telemetry_snapshot={
                    "event": "post_remediation_verification",
                    "verified": passed,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
        )

        return VerificationResponse(
            incident_id=updated.id,
            verified=passed,
            incident_status=updated.status,
            sample_count=sample_count,
            error_rate_percent=round(error_rate_percent, 4),
            avg_latency_ms=round(avg_latency_ms, 2),
        )
