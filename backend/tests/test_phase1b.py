"""Tests for Phase 1B: webhook ingestion and AI root-cause investigation."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.services.investigation_service import _GeminiDiagnosisOutput


def test_webhook_ingest_creates_incident(client: TestClient) -> None:
    """POST /api/v1/webhooks/incidents creates an incident with default timestamps."""
    payload = {
        "title": "Database connection pool exhausted",
        "description": "Timeout waiting for connection from pool.",
        "service_name": "orders-api",
        "severity": "CRITICAL",
        "source": "prometheus",
        "error_rate": "25.0000",
        "affected_requests": 1200,
    }
    resp = client.post("/api/v1/webhooks/incidents", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["incident_number"].startswith("INC-")
    assert data["status"] == "DETECTED"
    assert data["severity"] == "CRITICAL"
    assert data["service_name"] == "orders-api"


def test_investigate_incident_transitions_to_diagnosed(client: TestClient) -> None:
    """POST /api/v1/incidents/{id}/investigate persists analysis and sets status DIAGNOSED."""
    webhook_resp = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-AI-001",
            "title": "Redis cache miss spike",
            "service_name": "session-service",
            "severity": "HIGH",
        },
    )
    incident_id = webhook_resp.json()["id"]

    mock_output = _GeminiDiagnosisOutput(
        root_cause_summary="Redis eviction policy triggered under memory pressure.",
        suggested_remediation="Increase Redis maxmemory and add connection retry backoff.",
        confidence_score=0.91,
    )

    with patch(
        "app.services.investigation_service.GeminiInvestigationService._call_gemini",
        return_value=("gemini-2.5-flash", mock_output),
    ):
        inv_resp = client.post(f"/api/v1/incidents/{incident_id}/investigate")

    assert inv_resp.status_code == 201
    inv_data = inv_resp.json()
    assert inv_data["incident_id"] == incident_id
    assert inv_data["model_name"] == "gemini-2.5-flash"
    assert inv_data["confidence_score"] == 0.91

    inc_resp = client.get(f"/api/v1/incidents/{incident_id}")
    assert inc_resp.status_code == 200
    assert inc_resp.json()["status"] == "DIAGNOSED"

    list_resp = client.get(f"/api/v1/incidents/{incident_id}/investigations")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
