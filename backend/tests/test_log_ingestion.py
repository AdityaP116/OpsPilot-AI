"""Tests for bounded structured log ingestion into IncidentEvidence."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incident_evidence import IncidentEvidence


def test_ingest_logs_bounds_size_and_filters_window(
    client: TestClient, db_session: Session
) -> None:
    """POST /api/v1/incidents/{id}/ingest-logs filters by started_at and bounds log count."""
    now = datetime.now(timezone.utc)
    inc = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-LOG-1",
            "title": "Payment 500s",
            "service_name": "payment-api",
            "severity": "HIGH",
            "started_at": now.isoformat(),
            "detected_at": now.isoformat(),
        },
    ).json()

    fake_logs = [
        {"timestamp": (now - timedelta(minutes=10)).isoformat(), "level": "ERROR", "route": "/payments"},
        {"timestamp": (now + timedelta(seconds=5)).isoformat(), "level": "ERROR", "route": "/payments"},
        {"timestamp": (now + timedelta(seconds=10)).isoformat(), "level": "ERROR", "route": "/payments"},
    ]
    with patch(
        "app.services.log_ingestion_service.LogIngestionService._fetch_logs",
        return_value=fake_logs,
    ):
        resp = client.post(
            f"/api/v1/incidents/{inc['id']}/ingest-logs",
            params={"logs_url": "http://127.0.0.1:8001/admin/logs"},
        )

    assert resp.status_code == 200
    assert resp.json()["log_count"] == 2

    ev = db_session.scalar(select(IncidentEvidence))
    assert ev is not None
    assert ev.telemetry_snapshot["event"] == "log_evidence"
    assert len(ev.telemetry_snapshot["logs"]) == 2
