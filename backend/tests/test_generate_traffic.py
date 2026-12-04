"""Mocked tests for scripts/generate_traffic.py."""

from __future__ import annotations

import httpx

from scripts.generate_traffic import run_traffic


def test_generate_traffic_counts_and_fault_flags(monkeypatch):
    calls: list[tuple[str, str]] = []

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, path, json=None):
            calls.append(("POST", path))
            req = httpx.Request("POST", f"http://127.0.0.1:8001{path}")
            if path == "/admin/reset":
                return httpx.Response(200, json={"status": "reset"}, request=req)
            if path == "/admin/inject-fault":
                return httpx.Response(200, json={"status": "fault_injected"}, request=req)
            return httpx.Response(201 if len(calls) % 2 == 0 else 500, json={}, request=req)

    monkeypatch.setattr(httpx, "Client", FakeClient)
    summary = run_traffic(rate=20.0, duration=0.15, fault="null_customer_tier", reset=True)
    assert ("POST", "/admin/reset") in calls
    assert ("POST", "/admin/inject-fault") in calls
    assert summary["2xx"] + summary["5xx"] >= 1
    assert summary["p50_ms"] >= 0.0
    assert summary["p95_ms"] >= 0.0
