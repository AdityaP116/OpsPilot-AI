"""Tests for Phase B demo control endpoints and safety guards."""

from __future__ import annotations

import httpx
import pytest

from app.core.config import get_settings


@pytest.fixture(autouse=True)
def _reset_demo_env(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("ENABLE_DEMO_CONTROLS", "true")
    monkeypatch.setenv("API_KEY", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_demo_disabled_by_default(client, monkeypatch):
    monkeypatch.setenv("ENABLE_DEMO_CONTROLS", "false")
    get_settings.cache_clear()
    res = client.get("/api/v1/demo/status")
    assert res.status_code == 403


def test_demo_rejected_in_production(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_KEY", "prod-key")
    monkeypatch.setenv("ENABLE_DEMO_CONTROLS", "true")
    get_settings.cache_clear()
    res = client.post(
        "/api/v1/demo/start",
        headers={"X-API-Key": "prod-key"},
        json={"fault_type": "http_500", "error_rate": 0.5, "duration_seconds": 30},
    )
    assert res.status_code == 403


def test_demo_requires_api_key_when_set(client, monkeypatch):
    monkeypatch.setenv("API_KEY", "secret-demo-key")
    get_settings.cache_clear()
    res = client.get("/api/v1/demo/status")
    assert res.status_code in {401, 403}


def test_demo_start_stop_reset_status(client, monkeypatch):
    calls: list[tuple[str, str, dict | None]] = []

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def request(self, method, url, json=None):
            calls.append((method, url, json))
            if url.endswith("/admin/status"):
                return httpx.Response(200, json={"active": False, "expires_in_seconds": 0, "config": {}})
            if url.endswith("/admin/inject-fault"):
                return httpx.Response(200, json={"status": "fault_injected", "expires_in_seconds": 30})
            if url.endswith("/admin/stop"):
                return httpx.Response(200, json={"status": "stopped"})
            if url.endswith("/admin/reset"):
                return httpx.Response(200, json={"status": "reset"})
            return httpx.Response(404)

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    r1 = client.get("/api/v1/demo/status")
    assert r1.status_code == 200
    assert r1.json()["demo_enabled"] is True

    r2 = client.post(
        "/api/v1/demo/start",
        json={"fault_type": "combined", "error_rate": 0.7, "latency_ms": 2000, "duration_seconds": 30},
    )
    assert r2.status_code == 200
    assert calls[-1][2] == {
        "error_rate": 0.7,
        "latency_ms": 2000,
        "timeout": False,
        "duration_seconds": 30,
    }

    r3 = client.post("/api/v1/demo/stop")
    assert r3.status_code == 200
    assert r3.json()["status"] == "stopped"

    r4 = client.post("/api/v1/demo/reset")
    assert r4.status_code == 200
    assert r4.json()["status"] == "reset"


def test_demo_start_validation_bounds(client):
    res = client.post(
        "/api/v1/demo/start",
        json={"fault_type": "http_500", "error_rate": 1.5, "duration_seconds": 9999},
    )
    assert res.status_code == 422


def test_docs_disabled_in_production_and_enabled_in_development(monkeypatch):
    from app.main import create_app

    monkeypatch.setenv("APP_ENV", "development")
    get_settings.cache_clear()
    dev_app = create_app()
    assert dev_app.docs_url == "/docs"
    assert dev_app.redoc_url == "/redoc"
    assert dev_app.openapi_url == "/openapi.json"

    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    prod_app = create_app()
    assert prod_app.docs_url is None
    assert prod_app.redoc_url is None
    assert prod_app.openapi_url is None
