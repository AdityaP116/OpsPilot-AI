"""Deterministic incident detection engine with evidence persistence and Gemini trigger."""

import logging
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.incident_evidence import IncidentEvidence
from app.repositories.incident_evidence_repository import IncidentEvidenceRepository
from app.schemas.detection import DetectionEvaluateRequest, DetectionEvaluateResponse
from app.schemas.incident import IncidentCreate, IncidentUpdate
from app.services.incident_service import IncidentService
from app.services.investigation_service import GeminiInvestigationService

logger = logging.getLogger(__name__)

OPEN_STATUSES = {
    IncidentStatus.DETECTED,
    IncidentStatus.INVESTIGATING,
    IncidentStatus.DIAGNOSED,
    IncidentStatus.REMEDIATING,
    IncidentStatus.VERIFYING,
}


class DetectionService:
    """Evaluates rolling-window telemetry against deterministic thresholds."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.incident_service = IncidentService(db)
        self.investigation_service = GeminiInvestigationService(db)
        self.evidence_repo = IncidentEvidenceRepository(db)

    def _classify_severity(
        self, error_rate_percent: float, avg_latency_ms: float
    ) -> IncidentSeverity:
        """Deterministically classify severity from numeric metrics."""
        if error_rate_percent >= 50.0 or avg_latency_ms >= 5000.0:
            return IncidentSeverity.CRITICAL
        if error_rate_percent >= 25.0 or avg_latency_ms >= 2500.0:
            return IncidentSeverity.HIGH
        if error_rate_percent >= 10.0 or avg_latency_ms >= 1000.0:
            return IncidentSeverity.MEDIUM
        return IncidentSeverity.LOW

    def _get_open_incident(self, service_name: str) -> Incident | None:
        """Return an active (non-terminal) incident for the service, if any."""
        stmt = (
            select(Incident)
            .where(
                Incident.service_name == service_name,
                Incident.status.in_(OPEN_STATUSES),
            )
            .order_by(Incident.created_at.desc())
        )
        return self.db.scalar(stmt)

    def _resolve_incident_for_recovery(self, incident: Incident) -> Incident:
        """Transition an open incident directly to RESOLVED upon metric recovery."""
        return self.incident_service.update_incident_status(
            incident.id, IncidentUpdate(status=IncidentStatus.RESOLVED)
        )

    def evaluate(self, payload: DetectionEvaluateRequest) -> DetectionEvaluateResponse:
        """Evaluate rolling-window telemetry, detect/suppress/recover, and trigger Gemini."""
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(seconds=payload.window_seconds)

        window_samples = [
            s for s in payload.samples
            if (s.timestamp if s.timestamp.tzinfo else s.timestamp.replace(tzinfo=timezone.utc)) >= cutoff
        ]
        sample_count = len(window_samples)

        if sample_count < payload.min_samples:
            return DetectionEvaluateResponse(
                service_name=payload.service_name,
                action="insufficient_samples",
                sample_count=sample_count,
                error_rate_percent=0.0,
                avg_latency_ms=0.0,
            )

        error_count = sum(1 for s in window_samples if s.status_code >= 500)
        error_rate_percent = (error_count / sample_count) * 100.0
        avg_latency_ms = sum(s.latency_ms for s in window_samples) / sample_count

        breached = (
            error_rate_percent >= payload.error_rate_threshold_percent
            or avg_latency_ms >= payload.latency_threshold_ms
        )
        open_incident = self._get_open_incident(payload.service_name)

        if not breached:
            if open_incident is not None:
                resolved = self._resolve_incident_for_recovery(open_incident)
                return DetectionEvaluateResponse(
                    service_name=payload.service_name,
                    action="recovered",
                    incident_id=resolved.id,
                    sample_count=sample_count,
                    error_rate_percent=round(error_rate_percent, 4),
                    avg_latency_ms=round(avg_latency_ms, 2),
                )
            return DetectionEvaluateResponse(
                service_name=payload.service_name,
                action="healthy",
                sample_count=sample_count,
                error_rate_percent=round(error_rate_percent, 4),
                avg_latency_ms=round(avg_latency_ms, 2),
            )

        if open_incident is not None:
            return DetectionEvaluateResponse(
                service_name=payload.service_name,
                action="suppressed_duplicate",
                incident_id=open_incident.id,
                sample_count=sample_count,
                error_rate_percent=round(error_rate_percent, 4),
                avg_latency_ms=round(avg_latency_ms, 2),
            )

        severity = self._classify_severity(error_rate_percent, avg_latency_ms)
        try:
            incident = self.incident_service.create_incident(
                IncidentCreate(
                    incident_number=f"INC-{uuid.uuid4().hex[:8].upper()}",
                    title=f"Threshold breach on {payload.service_name} ({error_rate_percent:.1f}% 5xx, {avg_latency_ms:.0f}ms)",
                    description=(
                        f"Deterministic detection triggered: error_rate={error_rate_percent:.2f}%, "
                        f"avg_latency_ms={avg_latency_ms:.2f}, samples={sample_count}."
                    ),
                    service_name=payload.service_name,
                    severity=severity,
                    source="detection-engine",
                    error_rate=Decimal(f"{error_rate_percent:.4f}"),
                    affected_requests=error_count,
                    started_at=window_samples[0].timestamp,
                    detected_at=now,
                )
            )
        except IntegrityError:
            self.db.rollback()
            existing = self._get_open_incident(payload.service_name)
            return DetectionEvaluateResponse(
                service_name=payload.service_name,
                action="suppressed_duplicate",
                incident_id=existing.id if existing else None,
                sample_count=sample_count,
                error_rate_percent=round(error_rate_percent, 4),
                avg_latency_ms=round(avg_latency_ms, 2),
            )

        from app.services.notifier import schedule_notification

        schedule_notification(
            event_type="incident_opened",
            incident_id=str(incident.id),
            incident_number=incident.incident_number,
            service=incident.service_name,
            severity=str(incident.severity.value if hasattr(incident.severity, "value") else incident.severity),
            status=str(incident.status.value if hasattr(incident.status, "value") else incident.status),
        )

        evidence = IncidentEvidence(
            incident_id=incident.id,
            service_name=payload.service_name,
            sample_count=sample_count,
            error_rate_percent=round(error_rate_percent, 4),
            avg_latency_ms=round(avg_latency_ms, 2),
            telemetry_snapshot={
                "error_count": error_count,
                "window_seconds": payload.window_seconds,
                "recent_trace_ids": [s.trace_id for s in window_samples[-5:] if s.trace_id],
            },
        )
        self.evidence_repo.create_evidence(evidence)

        investigation_id: uuid.UUID | None = None
        investigation_status: str | None = None
        if payload.auto_investigate:
            try:
                inv = self.investigation_service.investigate_incident(incident.id)
                investigation_id = inv.id
                investigation_status = "completed"
            except AppException as exc:
                logger.warning("Gemini investigation skipped/failed for %s: %s", incident.id, exc.message)
                investigation_status = "failed"

        return DetectionEvaluateResponse(
            service_name=payload.service_name,
            action="incident_created",
            incident_id=incident.id,
            investigation_id=investigation_id,
            investigation_status=investigation_status,
            sample_count=sample_count,
            error_rate_percent=round(error_rate_percent, 4),
            avg_latency_ms=round(avg_latency_ms, 2),
        )
