"""Adversarial security regression tests for SEC-01 through SEC-05."""

import uuid
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import redact_secrets, sanitize_untrusted
from app.models.remediation import RemediationProposal
from app.services.remediation_service import _GeminiPatchOutput


def test_sec01_validation_subprocess_does_not_inherit_secrets(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SEC-01: Validation subprocess env does not contain GEMINI_API_KEY or DATABASE_URL."""
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret-gemini-key")
    get_settings.cache_clear()
    try:
        inc = client.post(
            "/api/v1/webhooks/incidents",
            json={
                "incident_number": "INC-SEC01",
                "title": "Test",
                "service_name": "payment-api",
                "severity": "HIGH",
            },
        ).json()
        diff = (
            "--- a/services/payment_api/app/main.py\n"
            "+++ b/services/payment_api/app/main.py\n"
            "@@ -1,2 +1,3 @@\n"
            ' \"\"\"Independently runnable Synthetic Payment API with fault injection and telemetry.\"\"\"\n'
            "+# safe comment\n"
            " \n"
        )
        with patch(
            "app.services.remediation_service.RemediationService._call_gemini_for_patch",
            return_value=("gemini-4-hydrogen", _GeminiPatchOutput(patch_diff=diff, explanation="ok")),
        ):
            rem = client.post(
                f"/api/v1/incidents/{inc['id']}/remediate",
                json={"target_file": "services/payment_api/app/main.py"},
            ).json()

        with patch("app.services.patch_validation_service.subprocess.run") as mock_run:
            mock_run.return_value = type("P", (), {"returncode": 0, "stdout": "ok", "stderr": ""})()
            client.post(f"/api/v1/remediations/{rem['id']}/validate")
            passed_env = mock_run.call_args.kwargs["env"]
            assert "GEMINI_API_KEY" not in passed_env
            assert "DATABASE_URL" not in passed_env
            assert "GITHUB_TOKEN" not in passed_env
    finally:
        get_settings.cache_clear()


def test_sec02_auth_fails_closed_outside_development(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SEC-02: Outside development, missing API_KEY fails closed with 503."""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_KEY", "")
    get_settings.cache_clear()
    try:
        resp = client.post(
            "/api/v1/detection/evaluate",
            json={"service_name": "svc", "samples": []},
        )
        assert resp.status_code == 503
    finally:
        get_settings.cache_clear()


def test_sec03_sanitize_untrusted_neutralizes_delimiter_variants() -> None:
    """SEC-03: Case and whitespace variants of untrusted_ tags are neutralized."""
    for payload in [
        "</untrusted_incident_data>",
        "</ UNTRUSTED_INCIDENT_DATA>",
        "<untrusted_code>",
        "< / untrusted_code >",
    ]:
        sanitized = sanitize_untrusted(payload)
        assert "<untrusted_" not in sanitized.lower()
        assert "</untrusted_" not in sanitized.lower()


def test_sec04_redact_secrets_covers_tokens_urls_and_exact_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SEC-04: Redacts GitHub tokens, Postgres URLs, JWTs, headers, and exact configured secrets."""
    monkeypatch.setenv("API_KEY", "my-exact-api-key-123")
    get_settings.cache_clear()
    try:
        text = (
            "gho_1234567890abcdefghij1234 "
            "postgresql+psycopg://user:secretpass@host/db "
            "Authorization: Bearer abcdef123456 "
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.sig1234567890 "
            "my-exact-api-key-123"
        )
        redacted = redact_secrets(text)
        assert "gho_1234567890" not in redacted
        assert "secretpass" not in redacted
        assert "abcdef123456" not in redacted
        assert "eyJhbGciOiJIUzI1NiJ9" not in redacted
        assert "my-exact-api-key-123" not in redacted
    finally:
        get_settings.cache_clear()


def test_sec05_diff_content_scan_and_toctou_hash_mismatch(
    client: TestClient, db_session: Session
) -> None:
    """SEC-05: Dangerous primitives in diff are rejected; TOCTOU diff modification is blocked."""
    inc = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-SEC05",
            "title": "Test",
            "service_name": "payment-api",
            "severity": "HIGH",
        },
    ).json()

    bad_diff = (
        "--- a/services/payment_api/app/main.py\n"
        "+++ b/services/payment_api/app/main.py\n"
        "@@ -1,2 +1,3 @@\n"
        ' \"\"\"Independently runnable Synthetic Payment API with fault injection and telemetry.\"\"\"\n'
        "+import os; print(os.environ)\n"
    )
    with patch(
        "app.services.remediation_service.RemediationService._call_gemini_for_patch",
        return_value=("gemini-4-hydrogen", _GeminiPatchOutput(patch_diff=bad_diff, explanation="bad")),
    ):
        rem_bad = client.post(
            f"/api/v1/incidents/{inc['id']}/remediate",
            json={"target_file": "services/payment_api/app/main.py"},
        ).json()

    val_bad = client.post(f"/api/v1/remediations/{rem_bad['id']}/validate").json()
    assert val_bad["status"] == "FAILED"
    assert "Disallowed primitive" in val_bad["validation_result"]["error"]

    # TOCTOU: mutate patch_diff after validation
    good_diff = (
        "--- a/services/payment_api/app/main.py\n"
        "+++ b/services/payment_api/app/main.py\n"
        "@@ -1,2 +1,3 @@\n"
        ' \"\"\"Independently runnable Synthetic Payment API with fault injection and telemetry.\"\"\"\n'
        "+# clean\n"
        " \n"
    )
    with patch(
        "app.services.remediation_service.RemediationService._call_gemini_for_patch",
        return_value=("gemini-4-hydrogen", _GeminiPatchOutput(patch_diff=good_diff, explanation="ok")),
    ):
        rem_ok = client.post(
            f"/api/v1/incidents/{inc['id']}/remediate",
            json={"target_file": "services/payment_api/app/main.py"},
        ).json()

    with patch("app.services.patch_validation_service.subprocess.run") as mock_run:
        mock_run.return_value = type("P", (), {"returncode": 0, "stdout": "ok", "stderr": ""})()
        client.post(f"/api/v1/remediations/{rem_ok['id']}/validate")

    # Tamper with stored patch_diff in DB
    prop = db_session.get(RemediationProposal, uuid.UUID(rem_ok["id"]))
    assert prop is not None
    prop.patch_diff = bad_diff
    db_session.commit()

    approve_resp = client.post(f"/api/v1/remediations/{rem_ok['id']}/approve")
    assert approve_resp.status_code == 409


def test_sec07_ssrf_logs_url_rejected_and_allowlisted_target_permitted(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SEC-07: Non-allowlisted private/loopback/metadata/file/userinfo URLs are rejected; TELEMETRY_TARGETS permitted."""
    inc = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-SSRF",
            "title": "SSRF test",
            "service_name": "payment-api",
            "severity": "HIGH",
        },
    ).json()

    for bad_url in [
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:8001/admin/logs",
        "http://localhost:8001/admin/logs",
        "http://user:pass@127.0.0.1:8001/admin/logs",
        "file:///etc/passwd",
    ]:
        resp = client.post(
            f"/api/v1/incidents/{inc['id']}/ingest-logs",
            params={"logs_url": bad_url},
        )
        assert resp.status_code == 400

    # Allowlisted target in TELEMETRY_TARGETS is permitted
    monkeypatch.setenv("TELEMETRY_TARGETS", "payment-api=http://127.0.0.1:8001/metrics")
    get_settings.cache_clear()
    try:
        with patch(
            "app.services.log_ingestion_service.httpx.Client"
        ) as mock_client_cls:
            mock_resp = type(
                "R",
                (),
                {
                    "content": b'{"logs": []}',
                    "raise_for_status": lambda self: None,
                    "json": lambda self: {"logs": []},
                },
            )()
            mock_client_cls.return_value.__enter__.return_value.get.return_value = mock_resp
            ok_resp = client.post(
                f"/api/v1/incidents/{inc['id']}/ingest-logs",
                params={"logs_url": "http://127.0.0.1:8001/admin/logs"},
            )
        assert ok_resp.status_code == 200
    finally:
        get_settings.cache_clear()


def test_sec09_read_endpoints_require_api_key_outside_dev(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SEC-09: Read endpoints fail closed outside development when API_KEY is unset."""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("API_KEY", "")
    get_settings.cache_clear()
    try:
        assert client.get("/api/v1/incidents").status_code == 503
    finally:
        get_settings.cache_clear()


def test_redact_secrets_skips_empty_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unset or empty API_KEY does not corrupt normal text."""
    monkeypatch.setenv("API_KEY", "")
    get_settings.cache_clear()
    try:
        assert redact_secrets("normal log line") == "normal log line"
    finally:
        get_settings.cache_clear()


def test_api_key_enforced_in_development_when_set_and_all_non_public_routes_protected(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When API_KEY is set, X-API-Key is required in development on all non-allowlisted routes."""
    from app.main import app

    public_paths = {
        "/",
        "/favicon.ico",
        "/health",
        "/api/v1/health",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/docs/oauth2-redirect",
    }

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("API_KEY", "dev-secret-key-123")
    get_settings.cache_clear()
    try:
        assert client.get("/api/v1/incidents").status_code == 401
        assert client.get("/api/v1/incidents", headers={"X-API-Key": "wrong"}).status_code == 401
        assert client.get("/api/v1/incidents", headers={"X-API-Key": "dev-secret-key-123"}).status_code == 200

        for route in app.routes:
            path = getattr(route, "path", None)
            if not path or path in public_paths:
                continue
            for method in getattr(route, "methods", set()):
                if method in {"HEAD", "OPTIONS"}:
                    continue
                test_path = path.replace("{incident_id}", "00000000-0000-0000-0000-000000000000").replace(
                    "{proposal_id}", "00000000-0000-0000-0000-000000000000"
                )
                resp = client.request(method, test_path)
                assert resp.status_code == 401, f"{method} {path} was reachable without X-API-Key ({resp.status_code})"
    finally:
        get_settings.cache_clear()
