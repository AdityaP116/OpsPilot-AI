"""Tests for Incident model and API endpoints."""

import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.incident import Incident, IncidentSeverity, IncidentStatus


def _sample_incident_payload(incident_number: str = "INC-1001", **overrides: object) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    payload = {
        "incident_number": incident_number,
        "title": "High 5xx rate on checkout-service",
        "description": "Elevated 502 responses from upstream payment gateway.",
        "service_name": "checkout-service",
        "severity": "HIGH",
        "source": "prometheus",
        "error_rate": "12.5000",
        "affected_requests": 420,
        "started_at": now,
        "detected_at": now,
    }
    payload.update(overrides)
    return payload


def test_model_unique_incident_number(db_session: Session) -> None:
    """Database enforces unique incident_number constraint."""
    now = datetime.now(timezone.utc)
    inc1 = Incident(
        incident_number="INC-DUP-1",
        title="First",
        service_name="auth-service",
        severity=IncidentSeverity.MEDIUM,
        status=IncidentStatus.DETECTED,
        source="datadog",
        started_at=now,
        detected_at=now,
    )
    inc2 = Incident(
        incident_number="INC-DUP-1",
        title="Duplicate",
        service_name="auth-service",
        severity=IncidentSeverity.MEDIUM,
        status=IncidentStatus.DETECTED,
        source="datadog",
        started_at=now,
        detected_at=now,
    )
    db_session.add(inc1)
    db_session.commit()

    db_session.add(inc2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_create_and_get_incident(client: TestClient) -> None:
    """POST /api/v1/incidents creates an incident and GET retrieves it."""
    payload = _sample_incident_payload("INC-2001")
    create_resp = client.post("/api/v1/incidents", json=payload)
    assert create_resp.status_code == 201
    data = create_resp.json()
    assert data["incident_number"] == "INC-2001"
    assert data["status"] == "DETECTED"
    assert data["severity"] == "HIGH"
    assert data["resolved_at"] is None
    assert "id" in data

    get_resp = client.get(f"/api/v1/incidents/{data['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == data["id"]


def test_create_duplicate_incident_number_returns_409(client: TestClient) -> None:
    """Creating an incident with an existing incident_number returns 409 Conflict."""
    payload = _sample_incident_payload("INC-2002")
    assert client.post("/api/v1/incidents", json=payload).status_code == 201
    dup_resp = client.post("/api/v1/incidents", json=payload)
    assert dup_resp.status_code == 409


def test_get_missing_incident_returns_404(client: TestClient) -> None:
    """GET /api/v1/incidents/{id} returns 404 for unknown UUID."""
    missing_id = uuid.uuid4()
    resp = client.get(f"/api/v1/incidents/{missing_id}")
    assert resp.status_code == 404


def test_list_incidents_filtering_and_pagination(client: TestClient) -> None:
    """GET /api/v1/incidents supports pagination, severity, status, and service_name filters."""
    client.post(
        "/api/v1/incidents",
        json=_sample_incident_payload("INC-3001", severity="LOW", service_name="billing"),
    )
    client.post(
        "/api/v1/incidents",
        json=_sample_incident_payload("INC-3002", severity="CRITICAL", service_name="checkout"),
    )
    client.post(
        "/api/v1/incidents",
        json=_sample_incident_payload("INC-3003", severity="CRITICAL", service_name="payments"),
    )

    resp_all = client.get("/api/v1/incidents?limit=2&skip=0")
    assert resp_all.status_code == 200
    body = resp_all.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2

    resp_crit = client.get("/api/v1/incidents?severity=CRITICAL")
    assert resp_crit.status_code == 200
    assert resp_crit.json()["total"] == 2

    resp_svc = client.get("/api/v1/incidents?service_name=payments&severity=CRITICAL")
    assert resp_svc.status_code == 200
    assert resp_svc.json()["total"] == 1
    assert resp_svc.json()["items"][0]["incident_number"] == "INC-3003"


def test_update_incident_status_and_invalid_transition(client: TestClient) -> None:
    """PATCH /api/v1/incidents/{id} enforces valid status transitions."""
    create_resp = client.post("/api/v1/incidents", json=_sample_incident_payload("INC-4001"))
    incident_id = create_resp.json()["id"]

    # Valid: DETECTED -> INVESTIGATING
    ok_resp = client.patch(
        f"/api/v1/incidents/{incident_id}",
        json={"status": "INVESTIGATING"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["status"] == "INVESTIGATING"

    # Invalid: INVESTIGATING -> VERIFYING (skips DIAGNOSED/REMEDIATING)
    bad_resp = client.patch(
        f"/api/v1/incidents/{incident_id}",
        json={"status": "VERIFYING"},
    )
    assert bad_resp.status_code == 422


def test_invalid_input_rejected(client: TestClient) -> None:
    """Invalid severity or extra fields are rejected with 422."""
    bad_payload = _sample_incident_payload("INC-5001", severity="EXTREME")
    resp = client.post("/api/v1/incidents", json=bad_payload)
    assert resp.status_code == 422

    extra_field_payload = _sample_incident_payload("INC-5002", id=str(uuid.uuid4()))
    resp2 = client.post("/api/v1/incidents", json=extra_field_payload)
    assert resp2.status_code == 422


def test_list_incident_evidence_endpoint(client: TestClient) -> None:
    """GET /api/v1/incidents/{id}/evidence returns 200 and empty list for new incident."""
    inc = client.post("/api/v1/incidents", json=_sample_incident_payload("INC-EV-EP")).json()
    resp = client.get(f"/api/v1/incidents/{inc['id']}/evidence")
    assert resp.status_code == 200
    assert resp.json() == []
