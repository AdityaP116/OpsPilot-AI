"""Tests for Phase 3A: Code-Fix Generation & Remediation Proposal."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.services.remediation_service import _GeminiPatchOutput


def test_remediation_rejects_disallowed_path_and_traversal(client: TestClient) -> None:
    """Path outside REMEDIATION_ALLOWED_PATHS or with '..' is rejected."""
    inc_resp = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-REM-1",
            "title": "Payment 500s",
            "service_name": "payment-api",
            "severity": "HIGH",
        },
    )
    inc_id = inc_resp.json()["id"]

    r_trav = client.post(
        f"/api/v1/incidents/{inc_id}/remediate",
        json={"target_file": "../backend/.env"},
    )
    assert r_trav.status_code == 400

    r_forbid = client.post(
        f"/api/v1/incidents/{inc_id}/remediate",
        json={"target_file": "README.md"},
    )
    assert r_forbid.status_code == 403


def test_remediation_proposes_patch_and_enforces_diff_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Valid allowlisted file produces a persisted RemediationProposal; oversized diff returns 422."""
    inc_resp = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-REM-2",
            "title": "Payment timeout",
            "service_name": "payment-api",
            "severity": "CRITICAL",
        },
    )
    inc_id = inc_resp.json()["id"]

    mock_patch = _GeminiPatchOutput(
        patch_diff="--- a/services/payment_api/app/main.py\n+++ b/services/payment_api/app/main.py\n@@ -1 +1 @@\n-old\n+new\n",
        explanation="Add retry around upstream payment call.",
    )
    with patch(
        "app.services.remediation_service.RemediationService._call_gemini_for_patch",
        return_value=("gemini-2.5-flash", mock_patch),
    ):
        resp = client.post(
            f"/api/v1/incidents/{inc_id}/remediate",
            json={"target_file": "services/payment_api/app/main.py"},
        )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "PROPOSED"
    assert data["target_file"] == "services/payment_api/app/main.py"

    list_resp = client.get(f"/api/v1/incidents/{inc_id}/remediations")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    # Enforce diff size limit
    monkeypatch.setenv("REMEDIATION_MAX_DIFF_CHARS", "200")
    get_settings.cache_clear()
    try:
        big_patch = _GeminiPatchOutput(patch_diff="x" * 250, explanation="Too big")
        with patch(
            "app.services.remediation_service.RemediationService._call_gemini_for_patch",
            return_value=("gemini-2.5-flash", big_patch),
        ):
            bad_resp = client.post(
                f"/api/v1/incidents/{inc_id}/remediate",
                json={"target_file": "services/payment_api/app/main.py"},
            )
        assert bad_resp.status_code == 422
    finally:
        get_settings.cache_clear()
