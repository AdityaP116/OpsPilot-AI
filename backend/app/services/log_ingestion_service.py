"""Pull-based structured log ingestion service for OpsPilot AI."""

import uuid
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.incident_evidence import IncidentEvidence
from app.repositories.incident_evidence_repository import IncidentEvidenceRepository
from app.services.incident_service import IncidentService

MAX_INGESTED_LOGS = 25


class LogIngestionService:
    """Pulls bounded structured logs from a monitored service and persists IncidentEvidence."""

    def __init__(self, db: Session, timeout_seconds: float = 5.0) -> None:
        self.db = db
        self.incident_service = IncidentService(db)
        self.evidence_repo = IncidentEvidenceRepository(db)
        self.timeout_seconds = timeout_seconds

    def _fetch_logs(self, logs_url: str, limit: int) -> list[dict]:
        """Fetch logs from the monitored service's /admin/logs endpoint."""
        with httpx.Client(timeout=self.timeout_seconds) as client:
            resp = client.get(logs_url, params={"limit": limit})
            resp.raise_for_status()
            return list(resp.json().get("logs", []))

    def ingest_for_incident(
        self, incident_id: uuid.UUID, logs_url: str, limit: int = MAX_INGESTED_LOGS
    ) -> IncidentEvidence:
        """Pull logs, filter to incident window, bound size, and persist as IncidentEvidence."""
        incident = self.incident_service.get_incident(incident_id)
        bounded_limit = min(limit, MAX_INGESTED_LOGS)

        try:
            raw_logs = self._fetch_logs(logs_url, bounded_limit)
        except Exception as exc:
            raise AppException(message=f"Failed to fetch logs: {exc}", status_code=502) from exc

        started = (
            incident.started_at
            if incident.started_at.tzinfo
            else incident.started_at.replace(tzinfo=timezone.utc)
        )
        filtered: list[dict] = []
        for entry in raw_logs:
            ts_str = entry.get("timestamp")
            if ts_str:
                ts = datetime.fromisoformat(ts_str)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if ts < started:
                    continue
            filtered.append(entry)
            if len(filtered) >= bounded_limit:
                break

        evidence = IncidentEvidence(
            incident_id=incident.id,
            service_name=incident.service_name,
            sample_count=len(filtered),
            error_rate_percent=float(incident.error_rate or 0.0),
            avg_latency_ms=0.0,
            telemetry_snapshot={
                "event": "log_evidence",
                "log_count": len(filtered),
                "logs": filtered,
            },
        )
        return self.evidence_repo.create_evidence(evidence)
