"""Tests for Phase 2B.1: Architectural Hardening."""

from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.incident_evidence import IncidentEvidence
from app.repositories.incident_evidence_repository import IncidentEvidenceRepository


def _make_samples(count: int, status_code: int = 200, latency_ms: float = 50.0) -> list[dict]:
    now = datetime.now(timezone.utc).isoformat()
    return [
        {
            "timestamp": now,
            "status_code": status_code,
            "latency_ms": latency_ms,
            "trace_id": f"trace-{i}",
            "path": "/payments",
        }
        for i in range(count)
    ]


def test_recovery_without_remediation_and_valid_resolution(client: TestClient) -> None:
    """Recovery transitions DETECTED -> RESOLVED directly without faking remediation."""
    bad = _make_samples(5, status_code=500, latency_ms=100.0)
    resp = client.post(
        "/api/v1/detection/evaluate",
        json={"service_name": "checkout-api", "samples": bad, "auto_investigate": False},
    )
    assert resp.status_code == 200
    incident_id = resp.json()["incident_id"]

    # Recover directly from DETECTED
    rec = client.post(
        "/api/v1/detection/evaluate",
        json={"service_name": "checkout-api", "samples": _make_samples(5, 200, 30.0)},
    )
    assert rec.status_code == 200
    assert rec.json()["action"] == "recovered"

    inc = client.get(f"/api/v1/incidents/{incident_id}").json()
    assert inc["status"] == "RESOLVED"
    assert inc["resolved_at"] is not None


def test_multiple_historical_resolved_incidents_allowed(client: TestClient) -> None:
    """Partial unique index allows multiple RESOLVED incidents for the same service."""
    bad = _make_samples(5, status_code=500)
    good = _make_samples(5, status_code=200)

    r1 = client.post(
        "/api/v1/detection/evaluate",
        json={"service_name": "billing-api", "samples": bad, "auto_investigate": False},
    )
    id1 = r1.json()["incident_id"]
    client.post("/api/v1/detection/evaluate", json={"service_name": "billing-api", "samples": good})

    r2 = client.post(
        "/api/v1/detection/evaluate",
        json={"service_name": "billing-api", "samples": bad, "auto_investigate": False},
    )
    assert r2.status_code == 200
    assert r2.json()["action"] == "incident_created"
    assert r2.json()["incident_id"] != id1


def test_concurrent_evaluation_integrity_error_suppressed_and_rolled_back(
    client: TestClient,
) -> None:
    """Simulated concurrent IntegrityError rolls back cleanly and returns suppressed_duplicate."""
    bad = _make_samples(5, status_code=500)
    with patch(
        "app.services.incident_service.IncidentService.create_incident",
        side_effect=IntegrityError("INSERT", {}, Exception("duplicate open incident")),
    ):
        resp = client.post(
            "/api/v1/detection/evaluate",
            json={"service_name": "concurrent-svc", "samples": bad, "auto_investigate": False},
        )
    assert resp.status_code == 200
    assert resp.json()["action"] == "suppressed_duplicate"


def test_evidence_repository_append_only(db_session: Session) -> None:
    """IncidentEvidenceRepository preserves historical evidence records."""
    now = datetime.now(timezone.utc)
    inc = Incident(
        incident_number="INC-EV-1",
        title="Latency spike",
        service_name="ev-svc",
        severity=IncidentSeverity.MEDIUM,
        status=IncidentStatus.DETECTED,
        source="detection-engine",
        started_at=now,
        detected_at=now,
    )
    db_session.add(inc)
    db_session.commit()
    db_session.refresh(inc)

    repo = IncidentEvidenceRepository(db_session)
    repo.create_evidence(
        IncidentEvidence(
            incident_id=inc.id,
            service_name="ev-svc",
            sample_count=5,
            error_rate_percent=20.0,
            avg_latency_ms=150.0,
            telemetry_snapshot={"window": 1},
        )
    )
    repo.create_evidence(
        IncidentEvidence(
            incident_id=inc.id,
            service_name="ev-svc",
            sample_count=10,
            error_rate_percent=40.0,
            avg_latency_ms=250.0,
            telemetry_snapshot={"window": 2},
        )
    )

    items = repo.list_by_incident(inc.id)
    assert len(items) == 2
    assert items[0].telemetry_snapshot == {"window": 1}
    assert items[1].telemetry_snapshot == {"window": 2}
