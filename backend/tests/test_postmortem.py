"""Tests for Phase 3F: Postmortem Generation."""

from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient


def test_postmortem_rejected_for_unresolved_incident(client: TestClient) -> None:
    """GET /api/v1/incidents/{id}/postmortem returns 409 if incident is not RESOLVED."""
    inc = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-PM-1",
            "title": "Unresolved incident",
            "service_name": "payment-api",
            "severity": "HIGH",
        },
    ).json()
    resp = client.get(f"/api/v1/incidents/{inc['id']}/postmortem")
    assert resp.status_code == 409


def test_postmortem_missing_data_and_model_fallback(client: TestClient) -> None:
    """Resolved incident with missing optional data yields 'not recorded' and omits Prevention on model failure."""
    inc = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-PM-2",
            "title": "Resolved without PR",
            "service_name": "payment-api",
            "severity": "MEDIUM",
        },
    ).json()
    now = datetime.now(timezone.utc).isoformat()
    client.post(
        f"/api/v1/incidents/{inc['id']}/verify",
        json={"samples": [{"timestamp": now, "status_code": 200, "latency_ms": 20.0, "path": "/"}]},
    )

    with patch(
        "app.services.postmortem_service.PostmortemService._generate_prevention",
        return_value=None,
    ):
        resp = client.get(f"/api/v1/incidents/{inc['id']}/postmortem")

    assert resp.status_code == 200
    md = resp.json()["markdown"]
    assert "## Summary" in md
    assert "## Timeline" in md
    assert "## Impact" in md
    assert "## Root Cause" in md
    assert "## Fix" in md
    assert "## Verification" in md
    assert "not recorded" in md
    assert "## Prevention" not in md


def test_postmortem_with_prevention_section(client: TestClient) -> None:
    """When Gemini returns prevention follow-ups, Prevention section is included."""
    inc = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-PM-3",
            "title": "Resolved with prevention",
            "service_name": "payment-api",
            "severity": "HIGH",
        },
    ).json()
    now = datetime.now(timezone.utc).isoformat()
    client.post(
        f"/api/v1/incidents/{inc['id']}/verify",
        json={"samples": [{"timestamp": now, "status_code": 200, "latency_ms": 20.0, "path": "/"}]},
    )

    with patch(
        "app.services.postmortem_service.PostmortemService._generate_prevention",
        return_value="- Add null check for customer_tier.",
    ):
        resp = client.get(f"/api/v1/incidents/{inc['id']}/postmortem")

    assert resp.status_code == 200
    md = resp.json()["markdown"]
    assert "## Prevention (AI-suggested follow-ups)" in md
    assert "Add null check for customer_tier." in md
