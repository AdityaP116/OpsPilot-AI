"""Tests for Phase 3C: Post-Remediation Regression Verification."""

from datetime import datetime, timezone

from fastapi.testclient import TestClient


def _samples(count: int, status_code: int = 200, latency_ms: float = 40.0) -> list[dict]:
    now = datetime.now(timezone.utc).isoformat()
    return [
        {"timestamp": now, "status_code": status_code, "latency_ms": latency_ms, "path": "/payments"}
        for _ in range(count)
    ]


def test_verify_recovery_passes_and_resolves_incident(client: TestClient) -> None:
    """Healthy post-fix telemetry resolves the incident and records verification evidence."""
    inc = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-VER-1",
            "title": "Payment 500s",
            "service_name": "payment-api",
            "severity": "HIGH",
        },
    ).json()

    resp = client.post(
        f"/api/v1/incidents/{inc['id']}/verify",
        json={"samples": _samples(5, 200, 35.0)},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verified"] is True
    assert data["incident_status"] == "RESOLVED"


def test_verify_recovery_fails_and_marks_incident_failed(client: TestClient) -> None:
    """Continued 500s during verification mark the incident FAILED."""
    inc = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-VER-2",
            "title": "Payment 500s",
            "service_name": "payment-api",
            "severity": "CRITICAL",
        },
    ).json()

    resp = client.post(
        f"/api/v1/incidents/{inc['id']}/verify",
        json={"samples": _samples(5, 500, 120.0)},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verified"] is False
    assert data["incident_status"] == "FAILED"


def test_verification_loop_flapping_fails_after_single_pass(client: TestClient) -> None:
    """Flapping (1 pass then 1 fail with required_consecutive_passes=2) marks incident FAILED."""
    inc = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-VER-FLAP",
            "title": "Flapping payment 500s",
            "service_name": "payment-api",
            "severity": "HIGH",
        },
    ).json()

    r1 = client.post(
        f"/api/v1/incidents/{inc['id']}/verify",
        json={"samples": _samples(5, 200, 30.0), "required_consecutive_passes": 2},
    )
    assert r1.status_code == 200
    assert r1.json()["incident_status"] == "DETECTED"

    r2 = client.post(
        f"/api/v1/incidents/{inc['id']}/verify",
        json={"samples": _samples(5, 500, 30.0), "required_consecutive_passes": 2},
    )
    assert r2.status_code == 200
    assert r2.json()["verified"] is False
    assert r2.json()["incident_status"] == "FAILED"
