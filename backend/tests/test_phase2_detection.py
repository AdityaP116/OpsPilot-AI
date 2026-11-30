"""Tests for Phase 2: Deterministic Incident Detection Engine & Gemini trigger."""

from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incident_evidence import IncidentEvidence
from app.services.investigation_service import _GeminiDiagnosisOutput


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


def test_detection_healthy_and_insufficient_samples(client: TestClient) -> None:
    """Detection reports insufficient_samples below min_samples and healthy when below thresholds."""
    resp_low = client.post(
        "/api/v1/detection/evaluate",
        json={"service_name": "payment-api", "samples": _make_samples(2), "min_samples": 5},
    )
    assert resp_low.status_code == 200
    assert resp_low.json()["action"] == "insufficient_samples"

    resp_ok = client.post(
        "/api/v1/detection/evaluate",
        json={"service_name": "payment-api", "samples": _make_samples(6, 200, 40.0)},
    )
    assert resp_ok.status_code == 200
    assert resp_ok.json()["action"] == "healthy"


def test_detection_creates_incident_persists_evidence_suppresses_and_recovers(
    client: TestClient,
    db_session: Session,
) -> None:
    """Full lifecycle: breach -> incident + evidence + Gemini -> duplicate suppression -> recovery."""
    mock_output = _GeminiDiagnosisOutput(
        root_cause_summary="Upstream payment gateway returning 500s.",
        suggested_remediation="Enable circuit breaker and retry with backoff.",
        confidence_score=0.94,
    )

    bad_samples = _make_samples(6, status_code=500, latency_ms=120.0)
    with patch(
        "app.services.investigation_service.GeminiInvestigationService._call_gemini",
        return_value=("gemini-2.5-flash", mock_output),
    ):
        resp = client.post(
            "/api/v1/detection/evaluate",
            json={"service_name": "payment-api", "samples": bad_samples},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["action"] == "incident_created"
    assert data["investigation_status"] == "completed"
    incident_id = data["incident_id"]

    # Evidence persisted
    evidence = db_session.scalar(select(IncidentEvidence))
    assert evidence is not None
    assert evidence.service_name == "payment-api"
    assert evidence.error_rate_percent == 100.0

    # Duplicate suppression on subsequent breach
    dup_resp = client.post(
        "/api/v1/detection/evaluate",
        json={"service_name": "payment-api", "samples": bad_samples},
    )
    assert dup_resp.status_code == 200
    assert dup_resp.json()["action"] == "suppressed_duplicate"
    assert dup_resp.json()["incident_id"] == incident_id

    # Recovery when healthy samples arrive
    rec_resp = client.post(
        "/api/v1/detection/evaluate",
        json={"service_name": "payment-api", "samples": _make_samples(6, 200, 35.0)},
    )
    assert rec_resp.status_code == 200
    assert rec_resp.json()["action"] == "recovered"

    inc_resp = client.get(f"/api/v1/incidents/{incident_id}")
    assert inc_resp.json()["status"] == "RESOLVED"
