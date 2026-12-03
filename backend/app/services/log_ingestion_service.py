"""Pull-based structured log ingestion service for OpsPilot AI."""

import ipaddress
import socket
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings

from app.core.exceptions import AppException
from app.core.security import redact_secrets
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

    def _validate_logs_url(self, logs_url: str) -> None:
        """Allow configured TELEMETRY_TARGETS (scheme+host+port); block userinfo and private/loopback IPs."""
        parsed = urlparse(logs_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise AppException(message="Invalid logs_url scheme or host.", status_code=400)
        if parsed.username or parsed.password:
            raise AppException(message="Userinfo not allowed in logs_url.", status_code=400)

        host = parsed.hostname.lower()
        port = parsed.port or (443 if parsed.scheme == "https" else 80)

        allowed_targets = set()
        for target_url in get_settings().parsed_telemetry_targets.values():
            tp = urlparse(target_url)
            if tp.hostname:
                t_port = tp.port or (443 if tp.scheme == "https" else 80)
                allowed_targets.add((tp.scheme, tp.hostname.lower(), t_port))

        if (parsed.scheme, host, port) in allowed_targets:
            return

        if host == "localhost":
            raise AppException(message="Loopback host not allowed in logs_url.", status_code=400)
        try:
            infos = socket.getaddrinfo(host, port)
            for info in infos:
                ip = ipaddress.ip_address(info[4][0])
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                    raise AppException(message="Private or loopback IP not allowed in logs_url.", status_code=400)
        except AppException:
            raise
        except OSError:
            raise AppException(message="Could not resolve logs_url host.", status_code=400)

    def _fetch_logs(self, logs_url: str, limit: int) -> list[dict]:
        """Fetch logs from the monitored service's /admin/logs endpoint without redirects."""
        self._validate_logs_url(logs_url)
        with httpx.Client(timeout=self.timeout_seconds, follow_redirects=False) as client:
            resp = client.get(logs_url, params={"limit": limit})
            resp.raise_for_status()
            if len(resp.content) > 512_000:
                raise AppException(message="Log response exceeds 512KB limit.", status_code=502)
            return list(resp.json().get("logs", []))

    def ingest_for_incident(
        self, incident_id: uuid.UUID, logs_url: str, limit: int = MAX_INGESTED_LOGS
    ) -> IncidentEvidence:
        """Pull logs, filter to incident window, bound size, and persist as IncidentEvidence."""
        incident = self.incident_service.get_incident(incident_id)
        bounded_limit = min(limit, MAX_INGESTED_LOGS)

        try:
            raw_logs = self._fetch_logs(logs_url, bounded_limit)
        except AppException:
            raise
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
            sanitized_entry = {
                k: redact_secrets(v) if isinstance(v, str) else v
                for k, v in entry.items()
            }
            filtered.append(sanitized_entry)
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
