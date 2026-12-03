"""Tests for the non-blocking n8n webhook notifier."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
import uuid

import httpx
import pytest

from app.core.config import get_settings
from app.core.security import redact_secrets
from app.services import notifier


@pytest.fixture(autouse=True)
def _reset_notifier_state(monkeypatch):
    notifier.clear_dedup_cache()
    monkeypatch.setenv("NOTIFY_WEBHOOK_URL", "")
    monkeypatch.setenv("NOTIFY_WEBHOOK_SECRET", "")
    monkeypatch.setenv("DASHBOARD_BASE_URL", "http://localhost:3000")
    get_settings.cache_clear()
    yield
    notifier.clear_dedup_cache()
    get_settings.cache_clear()


def test_disabled_by_default():
    assert notifier.schedule_notification(
        event_type="incident_opened",
        incident_id=str(uuid.uuid4()),
        incident_number="INC-001",
        service="payment-api",
        severity="critical",
        status="open",
    ) is False


def test_https_and_localhost_url_validation():
    assert notifier.validate_webhook_url("https://n8n.example.com/webhook/abc") is not None
    assert notifier.validate_webhook_url("http://localhost:5678/webhook/abc") is not None
    assert notifier.validate_webhook_url("http://127.0.0.1:5678/webhook/abc") is not None
    assert notifier.validate_webhook_url("http://n8n.example.com/webhook/abc") is None
    assert notifier.validate_webhook_url("file:///etc/passwd") is None


def test_dashboard_base_url_validation():
    assert notifier.validate_dashboard_base_url("https://ops.example.com/") == "https://ops.example.com"
    assert notifier.validate_dashboard_base_url("http://localhost:3000?foo=bar") == "http://localhost:3000"
    assert notifier.validate_dashboard_base_url("ftp://ops.example.com") == "http://localhost:3000"


def test_hmac_signature_over_exact_sent_bytes_and_redaction(monkeypatch):
    secret = "super-secret-webhook-key-123"
    webhook_url = "https://n8n.example.com/webhook/secret-path-xyz"
    monkeypatch.setenv("NOTIFY_WEBHOOK_URL", webhook_url)
    monkeypatch.setenv("NOTIFY_WEBHOOK_SECRET", secret)
    get_settings.cache_clear()

    # Exact-value redaction includes webhook URL and secret
    assert "[REDACTED]" in redact_secrets(f"leaked {webhook_url} and {secret}")

    sent_calls: list[tuple[str, bytes, dict[str, str]]] = []

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, *, content, headers):
            sent_calls.append((url, content, dict(headers)))
            return httpx.Response(200)

    monkeypatch.setattr(httpx, "Client", FakeClient)

    inc_id = str(uuid.uuid4())
    ok = notifier.schedule_notification(
        event_type="pr_ready",
        incident_id=inc_id,
        incident_number="INC-100",
        service="payment\x00-\napi-ghp_1234567890abcdef1234567890abcdef1234",
        severity="high",
        status="remediating",
        pr_url="https://github.com/org/repo/pull/42",
        remediation_id="rem-1",
    )
    assert ok is True
    # Wait briefly for daemon thread
    deadline = time.time() + 1.0
    while not sent_calls and time.time() < deadline:
        time.sleep(0.01)

    assert len(sent_calls) == 1
    url, body_bytes, headers = sent_calls[0]
    assert url == webhook_url
    assert isinstance(body_bytes, bytes)

    ts = headers["X-OpsPilot-Timestamp"]
    sig_header = headers["X-OpsPilot-Signature"]
    expected = hmac.new(
        secret.encode("utf-8"),
        f"{ts}.".encode("utf-8") + body_bytes,
        hashlib.sha256,
    ).hexdigest()
    assert sig_header == f"sha256={expected}"

    parsed = json.loads(body_bytes.decode("utf-8"))
    assert "\x00" not in parsed["service"]
    assert "\n" not in parsed["service"]
    assert "ghp_" not in parsed["service"]
    assert parsed["pr_url"] == "https://github.com/org/repo/pull/42"
    assert parsed["dashboard_url"] == f"http://localhost:3000/incidents/{inc_id}"


def test_deduplication_keys(monkeypatch):
    monkeypatch.setenv("NOTIFY_WEBHOOK_URL", "http://localhost:5678/webhook/test")
    get_settings.cache_clear()
    monkeypatch.setattr(notifier, "_send_sync", lambda *args, **kwargs: None)

    inc_id = str(uuid.uuid4())
    assert notifier.schedule_notification(
        event_type="incident_opened",
        incident_id=inc_id,
        incident_number="INC-1",
        service="svc",
        severity="high",
        status="open",
    ) is True
    # Duplicate incident_opened suppressed
    assert notifier.schedule_notification(
        event_type="incident_opened",
        incident_id=inc_id,
        incident_number="INC-1",
        service="svc",
        severity="high",
        status="open",
    ) is False
    # pr_ready with different remediation_id is allowed
    assert notifier.schedule_notification(
        event_type="pr_ready",
        incident_id=inc_id,
        incident_number="INC-1",
        service="svc",
        severity="high",
        status="remediating",
        pr_url="https://github.com/o/r/pull/1",
        remediation_id="rem-1",
    ) is True
    assert notifier.schedule_notification(
        event_type="pr_ready",
        incident_id=inc_id,
        incident_number="INC-1",
        service="svc",
        severity="high",
        status="remediating",
        pr_url="https://github.com/o/r/pull/1",
        remediation_id="rem-1",
    ) is False
    assert notifier.schedule_notification(
        event_type="pr_ready",
        incident_id=inc_id,
        incident_number="INC-1",
        service="svc",
        severity="high",
        status="remediating",
        pr_url="https://github.com/o/r/pull/2",
        remediation_id="rem-2",
    ) is True


def test_payload_size_cap(monkeypatch):
    monkeypatch.setattr(notifier, "MAX_PAYLOAD_BYTES", 50)
    built = notifier.build_signed_request(
        event_type="incident_opened",
        incident_id=str(uuid.uuid4()),
        incident_number="INC-999",
        service="payment-api",
        severity="critical",
        status="open",
    )
    assert built is None


def test_no_url_in_logs_and_non_blocking_on_timeout(monkeypatch, caplog):
    webhook_url = "https://n8n.example.com/webhook/secret-token-999"
    monkeypatch.setenv("NOTIFY_WEBHOOK_URL", webhook_url)
    get_settings.cache_clear()

    def slow_post(*args, **kwargs):
        time.sleep(0.2)
        raise httpx.ReadTimeout("timed out")

    class SlowClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        post = slow_post

    monkeypatch.setattr(httpx, "Client", SlowClient)

    with caplog.at_level(logging.WARNING):
        start = time.monotonic()
        ok = notifier.schedule_notification(
            event_type="verified_resolved",
            incident_id=str(uuid.uuid4()),
            incident_number="INC-2",
            service="payment-api",
            severity="low",
            status="resolved",
        )
        elapsed = time.monotonic() - start

    assert ok is True
    # Scheduling returns immediately without waiting for the slow webhook
    assert elapsed < 0.1
    time.sleep(0.3)
    for rec in caplog.records:
        assert webhook_url not in rec.getMessage()


def test_notifier_failure_does_not_affect_caller_transaction(db_session, monkeypatch):
    from datetime import datetime, timezone
    from app.schemas.detection import DetectionEvaluateRequest, TelemetrySample
    from app.services.detection_service import DetectionService
    from app.services.incident_service import IncidentService

    monkeypatch.setenv("NOTIFY_WEBHOOK_URL", "http://localhost:5678/webhook/test")
    get_settings.cache_clear()

    def boom(*args, **kwargs):
        raise RuntimeError("notifier exploded")

    monkeypatch.setattr("app.services.notifier.build_signed_request", boom)

    now = datetime.now(timezone.utc)
    samples = [
        TelemetrySample(status_code=500, latency_ms=100.0, timestamp=now)
        for _ in range(5)
    ]
    # DetectionService.evaluate must still commit the incident even if notifier raises
    try:
        res = DetectionService(db_session).evaluate(
            DetectionEvaluateRequest(service_name="payment-api", samples=samples)
        )
        assert res.action == "incident_created"
        assert res.incident_id is not None
        inc = IncidentService(db_session).get_incident(res.incident_id)
        assert inc.service_name == "payment-api"
    except RuntimeError:
        pytest.fail("Notifier failure should not propagate or roll back caller transaction")
