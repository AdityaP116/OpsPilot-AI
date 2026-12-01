"""Tests for Phase 3B: GitHub PR Remediation."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.services.github_adapter import PullRequestResult
from app.services.remediation_service import _GeminiPatchOutput


def test_ship_remediation_opens_pr_and_updates_status(client: TestClient) -> None:
    """POST /api/v1/remediations/{id}/ship opens a PR via GitHubAdapter and sets APPLIED."""
    inc_resp = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-GH-1",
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
    proposal_id = rem_resp.json()["id"]

    fake_pr = PullRequestResult(
        pr_url="https://github.com/AdityaP116/OpsPilot-AI/pull/42",
        pr_number=42,
        branch_name=f"opspilot/fix-{proposal_id[:8]}",
    )
    with patch(
        "app.services.github_adapter.GitHubAdapter.create_remediation_pr",
        return_value=fake_pr,
    ):
        ship_resp = client.post(f"/api/v1/remediations/{proposal_id}/ship")

    assert ship_resp.status_code == 200
    data = ship_resp.json()
    assert data["status"] == "APPLIED"
    assert data["pr_number"] == 42
    assert data["pr_url"] == "https://github.com/AdityaP116/OpsPilot-AI/pull/42"


def test_ship_remediation_missing_github_config_returns_503(client: TestClient) -> None:
    """Shipping without GITHUB_TOKEN/GITHUB_REPO returns 503."""
    inc_resp = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": "INC-GH-2",
            "title": "Payment 500s",
            "service_name": "payment-api",
            "severity": "HIGH",
        },
    )
    inc_id = inc_resp.json()["id"]

    mock_patch = _GeminiPatchOutput(
        patch_diff="--- a/services/payment_api/app/main.py\n+++ b/services/payment_api/app/main.py\n@@ -1 +1 @@\n-old\n+new\n",
        explanation="Fix.",
    )
    with patch(
        "app.services.remediation_service.RemediationService._call_gemini_for_patch",
        return_value=("gemini-2.5-flash", mock_patch),
    ):
        rem_resp = client.post(
            f"/api/v1/incidents/{inc_id}/remediate",
            json={"target_file": "services/payment_api/app/main.py"},
        )
    proposal_id = rem_resp.json()["id"]

    ship_resp = client.post(f"/api/v1/remediations/{proposal_id}/ship")
    assert ship_resp.status_code == 503
