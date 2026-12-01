"""Tests for Phase 3B/3D: GitHub PR Remediation, Gate, and Idempotency."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.services.github_adapter import PullRequestResult
from app.services.remediation_service import _GeminiPatchOutput


def _create_proposal(client: TestClient, number: str) -> str:
    inc_resp = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": number,
            "title": "Payment 500s",
            "service_name": "payment-api",
            "severity": "HIGH",
        },
    )
    inc_id = inc_resp.json()["id"]

    mock_patch = _GeminiPatchOutput(
        patch_diff="--- a/services/payment_api/app/main.py\n+++ b/services/payment_api/app/main.py\n@@ -1 +1 @@\n-old\n+new\n",
        explanation="Fix upstream timeout.",
    )
    with patch(
        "app.services.remediation_service.RemediationService._call_gemini_for_patch",
        return_value=("gemini-2.5-flash", mock_patch),
    ):
        rem_resp = client.post(
            f"/api/v1/incidents/{inc_id}/remediate",
            json={"target_file": "services/payment_api/app/main.py"},
        )
    return rem_resp.json()["id"]


def test_ship_requires_approval_gate_and_is_idempotent(client: TestClient) -> None:
    """Shipping unapproved proposal returns 409; approve -> ship opens PR; re-ship is idempotent."""
    proposal_id = _create_proposal(client, "INC-GH-1")

    # Gate blocks unapproved ship
    blocked = client.post(f"/api/v1/remediations/{proposal_id}/ship")
    assert blocked.status_code == 409

    # Approve
    approved = client.post(f"/api/v1/remediations/{proposal_id}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"

    fake_pr = PullRequestResult(
        pr_url="https://github.com/AdityaP116/OpsPilot-AI/pull/42",
        pr_number=42,
        branch_name=f"opspilot/fix-{proposal_id[:8]}",
    )
    with patch(
        "app.services.github_adapter.GitHubAdapter.create_remediation_pr",
        return_value=fake_pr,
    ) as mock_pr:
        ship_resp = client.post(f"/api/v1/remediations/{proposal_id}/ship")
        assert ship_resp.status_code == 200
        assert ship_resp.json()["status"] == "APPLIED"
        assert ship_resp.json()["pr_number"] == 42

        # Idempotent re-ship does not call GitHub again
        reship = client.post(f"/api/v1/remediations/{proposal_id}/ship")
        assert reship.status_code == 200
        assert mock_pr.call_count == 1


def test_ship_remediation_missing_github_config_returns_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shipping an approved proposal without GITHUB_TOKEN/GITHUB_REPO returns 503."""
    monkeypatch.setenv("GITHUB_TOKEN", "")
    monkeypatch.setenv("GITHUB_REPO", "")
    get_settings.cache_clear()
    try:
        proposal_id = _create_proposal(client, "INC-GH-2")
        client.post(f"/api/v1/remediations/{proposal_id}/approve")
        ship_resp = client.post(f"/api/v1/remediations/{proposal_id}/ship")
        assert ship_resp.status_code == 503
    finally:
        get_settings.cache_clear()
