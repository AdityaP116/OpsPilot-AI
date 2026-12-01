"""Tests for ToolInvestigatorService using a scripted fake ModelClient."""

import json
from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.incident_evidence import IncidentEvidence
from app.services.tool_investigator import (
    ModelStepResult,
    ToolCallRequest,
    ToolInvestigatorService,
)


class ScriptedFakeModelClient:
    """Deterministic fake ModelClient returning scripted steps."""

    def __init__(self, steps: list[ModelStepResult]) -> None:
        self._steps = list(steps)

    def generate_step(self, messages: list[dict[str, str]]) -> ModelStepResult:
        return self._steps.pop(0)


def _create_incident_with_evidence(db_session: Session, number: str) -> Incident:
    now = datetime.now(timezone.utc)
    inc = Incident(
        incident_number=number,
        title="Payment 500s",
        service_name="payment-api",
        severity=IncidentSeverity.HIGH,
        status=IncidentStatus.DETECTED,
        source="detection-engine",
        started_at=now,
        detected_at=now,
    )
    db_session.add(inc)
    db_session.commit()
    db_session.refresh(inc)

    db_session.add(
        IncidentEvidence(
            incident_id=inc.id,
            service_name="payment-api",
            sample_count=10,
            error_rate_percent=50.0,
            avg_latency_ms=120.0,
            telemetry_snapshot={"error_count": 5, "fault_name": "null_customer_tier"},
        )
    )
    db_session.commit()
    return inc


def test_tool_investigator_normal_flow(db_session: Session) -> None:
    """Normal tool-calling flow verifies citations and marks incident DIAGNOSED."""
    inc = _create_incident_with_evidence(db_session, "INC-TOOL-1")
    fake = ScriptedFakeModelClient(
        [
            ModelStepResult(tool_calls=[ToolCallRequest(name="query_incident_evidence")]),
            ModelStepResult(
                final_json=json.dumps(
                    {
                        "root_cause": "Null customer_tier causes AttributeError.",
                        "confidence": 0.92,
                        "cited_evidence": ["null_customer_tier"],
                        "suspected_files": ["services/payment_api/app/main.py"],
                        "recommended_action_type": "code_fix",
                    }
                )
            ),
        ]
    )
    svc = ToolInvestigatorService(db_session, model_client=fake)
    inv = svc.investigate(inc.id)
    assert inv.confidence_score == 0.92
    db_session.refresh(inc)
    assert inc.status == IncidentStatus.DIAGNOSED


def test_tool_investigator_hallucinated_citation_rejected(db_session: Session) -> None:
    """Citations not present in any tool output are rejected with 422."""
    inc = _create_incident_with_evidence(db_session, "INC-TOOL-2")
    fake = ScriptedFakeModelClient(
        [
            ModelStepResult(tool_calls=[ToolCallRequest(name="query_metrics", args={"window": 300})]),
            ModelStepResult(
                final_json=json.dumps(
                    {
                        "root_cause": "Fake cause",
                        "confidence": 0.8,
                        "cited_evidence": ["nonexistent_log_line_xyz"],
                        "suspected_files": [],
                        "recommended_action_type": "unknown",
                    }
                )
            ),
        ]
    )
    svc = ToolInvestigatorService(db_session, model_client=fake)
    with pytest.raises(AppException) as exc_info:
        svc.investigate(inc.id)
    assert exc_info.value.status_code == 422
    db_session.refresh(inc)
    assert inc.status == IncidentStatus.FAILED


def test_tool_investigator_step_limit_malformed_json_and_tool_error(db_session: Session) -> None:
    """Step limit, malformed JSON, and tool errors all fail safely."""
    # 1. Step limit
    inc1 = _create_incident_with_evidence(db_session, "INC-TOOL-3")
    fake_loop = ScriptedFakeModelClient(
        [ModelStepResult(tool_calls=[ToolCallRequest(name="query_metrics")]) for _ in range(3)]
    )
    with pytest.raises(AppException) as e1:
        ToolInvestigatorService(db_session, model_client=fake_loop, max_steps=2).investigate(inc1.id)
    assert e1.value.status_code == 502

    # 2. Malformed JSON
    inc2 = _create_incident_with_evidence(db_session, "INC-TOOL-4")
    fake_bad_json = ScriptedFakeModelClient([ModelStepResult(final_json="{not-json")])
    with pytest.raises(AppException) as e2:
        ToolInvestigatorService(db_session, model_client=fake_bad_json).investigate(inc2.id)
    assert e2.value.status_code == 502

    # 3. Tool error (disallowed path)
    inc3 = _create_incident_with_evidence(db_session, "INC-TOOL-5")
    fake_bad_tool = ScriptedFakeModelClient(
        [ModelStepResult(tool_calls=[ToolCallRequest(name="read_repo_file", args={"path": "../.env"})])]
    )
    with pytest.raises(AppException) as e3:
        ToolInvestigatorService(db_session, model_client=fake_bad_tool).investigate(inc3.id)
    assert e3.value.status_code == 502
