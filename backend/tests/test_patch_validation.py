"""Tests for isolated PatchValidationService."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.services.remediation_service import _GeminiPatchOutput


def _create_proposal(client: TestClient, diff: str) -> str:
    inc = client.post(
        "/api/v1/webhooks/incidents",
        json={
            "incident_number": f"INC-PV-{abs(hash(diff)) % 10000}",
            "title": "Payment 500s",
            "service_name": "payment-api",
            "severity": "HIGH",
        },
    ).json()

    mock_patch = _GeminiPatchOutput(patch_diff=diff, explanation="Test patch")
    with patch(
        "app.services.remediation_service.RemediationService._call_gemini_for_patch",
        return_value=("gemini-2.5-flash", mock_patch),
    ):
        rem = client.post(
            f"/api/v1/incidents/{inc['id']}/remediate",
            json={"target_file": "services/payment_api/app/main.py"},
        ).json()
    return rem["id"]


def test_validate_valid_patch_passes(client: TestClient) -> None:
    """A valid no-op/comment patch in temp copy passes payment_api pytest and sets VALIDATED."""
    diff = (
        "--- a/services/payment_api/app/main.py\n"
        "+++ b/services/payment_api/app/main.py\n"
        "@@ -1,3 +1,4 @@\n"
        ' \"\"\"Independently runnable Synthetic Payment API with fault injection and telemetry.\"\"\"\n'
        "+# validated comment\n"
        " \n"
        " import asyncio\n"
    )
    pid = _create_proposal(client, diff)
    resp = client.post(f"/api/v1/remediations/{pid}/validate")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "VALIDATED"
    assert data["validation_result"]["passed"] is True


def test_validate_patch_does_not_apply_fails(client: TestClient) -> None:
    """A diff whose context does not match fails cleanly without touching live tree."""
    diff = (
        "--- a/services/payment_api/app/main.py\n"
        "+++ b/services/payment_api/app/main.py\n"
        "@@ -1,2 +1,2 @@\n"
        "-THIS_LINE_DOES_NOT_EXIST\n"
        "+NEW_LINE\n"
    )
    pid = _create_proposal(client, diff)
    resp = client.post(f"/api/v1/remediations/{pid}/validate")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "FAILED"
    assert data["validation_result"]["passed"] is False
    assert "Patch failed to apply" in data["validation_result"]["error"]


def test_validate_patch_breaking_tests_fails(client: TestClient) -> None:
    """A diff that breaks syntax/tests fails validation and sets FAILED."""
    diff = (
        "--- a/services/payment_api/app/main.py\n"
        "+++ b/services/payment_api/app/main.py\n"
        "@@ -1,2 +1,3 @@\n"
        ' \"\"\"Independently runnable Synthetic Payment API with fault injection and telemetry.\"\"\"\n'
        "+this is invalid python syntax !!!\n"
        " \n"
    )
    pid = _create_proposal(client, diff)
    resp = client.post(f"/api/v1/remediations/{pid}/validate")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "FAILED"
    assert data["validation_result"]["passed"] is False
