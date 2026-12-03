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
        """Evaluate post-fix telemetry against thresholds & baseline, with flapping protection."""
        incident = self.incident_service.get_incident(incident_id)
        history = self.evidence_repo.list_by_incident(incident.id)
        baseline = history[0] if history else None

        sample_count = len(payload.samples)
        error_count = sum(1 for s in payload.samples if s.status_code >= 500)
        error_rate_percent = (error_count / sample_count) * 100.0
        avg_latency_ms = sum(s.latency_ms for s in payload.samples) / sample_count

        passed = (
            error_rate_percent < payload.error_rate_threshold_percent
            and avg_latency_ms < payload.latency_threshold_ms
        )

        # Count consecutive passing verification windows
        prior_passes = 0
        for ev in reversed(history):
            snap = ev.telemetry_snapshot if isinstance(ev.telemetry_snapshot, dict) else {}
            if snap.get("event") == "post_remediation_verification" and snap.get("verified") is True:
                prior_passes += 1
            elif snap.get("event") == "post_remediation_verification":
                break

        if not passed:
            updated = self.incident_service.update_incident_status(
                incident.id, IncidentUpdate(status=IncidentStatus.FAILED)
            )
            outcome = "verification_failed"
        elif prior_passes + 1 >= payload.required_consecutive_passes:
            updated = self.incident_service.update_incident_status(
                incident.id, IncidentUpdate(status=IncidentStatus.RESOLVED)
            )
            outcome = "verified_resolved"
        else:
            updated = incident
            outcome = "verifying_window_passed"

        self.evidence_repo.create_evidence(
            IncidentEvidence(
                incident_id=incident.id,
                service_name=incident.service_name,
                sample_count=sample_count,
                error_rate_percent=round(error_rate_percent, 4),
                avg_latency_ms=round(avg_latency_ms, 2),
                telemetry_snapshot={
                    "event": "post_remediation_verification",
                    "outcome": outcome,
                    "verified": passed,
                    "before_error_rate_percent": baseline.error_rate_percent if baseline else None,
                    "before_avg_latency_ms": baseline.avg_latency_ms if baseline else None,
                    "after_error_rate_percent": round(error_rate_percent, 4),
                    "after_avg_latency_ms": round(avg_latency_ms, 2),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
        )

        if outcome in {"verified_resolved", "verification_failed"}:
            from app.services.notifier import schedule_notification

            schedule_notification(
                event_type=outcome,
                incident_id=str(updated.id),
                incident_number=updated.incident_number,
                service=updated.service_name,
                severity=str(updated.severity.value if hasattr(updated.severity, "value") else updated.severity),
                status=str(updated.status.value if hasattr(updated.status, "value") else updated.status),
            )

        return VerificationResponse(
            incident_id=updated.id,
            verified=passed,
            incident_status=updated.status,
            sample_count=sample_count,
            error_rate_percent=round(error_rate_percent, 4),
            avg_latency_ms=round(avg_latency_ms, 2),
        )
