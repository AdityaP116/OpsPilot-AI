"""Evaluation harness for OpsPilot AI (fake and live modes)."""

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure backend/ is on sys.path when invoked directly
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.schemas.detection import DetectionEvaluateRequest, TelemetrySample  # noqa: E402
from app.schemas.verification import VerificationRequest  # noqa: E402
from app.services.detection_service import DetectionService  # noqa: E402
from app.services.investigation_service import (  # noqa: E402
    GeminiInvestigationService,
    _GeminiDiagnosisOutput,
)
from app.services.patch_validation_service import PatchValidationService  # noqa: E402
from app.services.remediation_service import RemediationService, _GeminiPatchOutput  # noqa: E402
from app.services.verification_service import VerificationService  # noqa: E402

FAULT_CATALOG: dict[str, dict[str, object]] = {
    "null_customer_tier": {
        "expected_keywords": ["customer_tier", "none", "attributeerror"],
        "expected_file": "services/payment_api/app/main.py",
    },
    "slow_tax_lookup": {
        "expected_keywords": ["latency", "slow", "sleep"],
        "expected_file": "services/payment_api/app/main.py",
    },
    "bad_currency_threshold": {
        "expected_keywords": ["currency", "threshold", "valueerror"],
        "expected_file": "services/payment_api/app/main.py",
    },
    "division_by_zero_fee": {
        "expected_keywords": ["division", "zero", "zerodivisionerror"],
        "expected_file": "services/payment_api/app/main.py",
    },
}


@dataclass
class FaultRunResult:
    """Result of a single evaluation run for one fault."""

    fault_name: str
    run_index: int
    detected: bool
    root_cause_matched: bool
    patch_validated: bool
    verified_resolved: bool | None
    error: str | None
    stage_timings_ms: dict[str, float]


def matches_ground_truth(root_cause: str, expected_keywords: list[str]) -> bool:
    """Deterministic keyword match against ground-truth expectations."""
    lower = root_cause.lower()
    return any(kw.lower() in lower for kw in expected_keywords)


def _sqlite_session_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def _run_single_fault(
    db: Session,
    fault_name: str,
    run_index: int,
    mode: str,
    verify: bool,
) -> FaultRunResult:
    spec = FAULT_CATALOG[fault_name]
    timings: dict[str, float] = {}
    detected = False
    matched = False
    patch_ok = False
    verified: bool | None = None
    error_msg: str | None = None

    try:
        now = datetime.now(timezone.utc)
        t0 = time.perf_counter()
        samples = [
            TelemetrySample(
                timestamp=now,
                status_code=200 if fault_name == "slow_tax_lookup" else 500,
                latency_ms=1500.0 if fault_name == "slow_tax_lookup" else 50.0,
                path="/payments",
            )
            for _ in range(5)
        ]
        det = DetectionService(db).evaluate(
            DetectionEvaluateRequest(
                service_name=f"payment-api-{fault_name}-{run_index}",
                samples=samples,
                auto_investigate=False,
            )
        )
        timings["detection"] = round((time.perf_counter() - t0) * 1000, 2)
        if det.incident_id is None:
            raise RuntimeError(f"Detection did not create incident: {det.action}")
        detected = True

        t1 = time.perf_counter()
        if mode == "fake":
            fake_diag = _GeminiDiagnosisOutput(
                root_cause_summary=f"Fault {fault_name} triggered ({', '.join(spec['expected_keywords'])})",
                suggested_remediation="Fix the fault in payment_api.",
                confidence_score=0.9,
            )
            with patch.object(
                GeminiInvestigationService,
                "_call_gemini",
                return_value=("fake-model", fake_diag),
            ):
                inv = GeminiInvestigationService(db).investigate_incident(det.incident_id)
        else:
            inv = GeminiInvestigationService(db).investigate_incident(det.incident_id)
        timings["investigation"] = round((time.perf_counter() - t1) * 1000, 2)
        matched = matches_ground_truth(inv.root_cause_summary, list(spec["expected_keywords"]))

        t2 = time.perf_counter()
        target_file = str(spec["expected_file"])
        if mode == "fake":
            noop_diff = (
                "--- a/services/payment_api/app/main.py\n"
                "+++ b/services/payment_api/app/main.py\n"
                "@@ -1,2 +1,3 @@\n"
                ' \"\"\"Independently runnable Synthetic Payment API with fault injection and telemetry.\"\"\"\n'
                "+# eval patch\n"
                " \n"
            )
            with patch.object(
                RemediationService,
                "_call_gemini_for_patch",
                return_value=("fake-model", _GeminiPatchOutput(patch_diff=noop_diff, explanation="eval")),
            ):
                prop = RemediationService(db).propose_remediation(det.incident_id, target_file)
        else:
            prop = RemediationService(db).propose_remediation(det.incident_id, target_file)
        val = PatchValidationService(db).validate_proposal(prop.id)
        patch_ok = bool(val.validation_result and val.validation_result.get("passed"))
        timings["remediation"] = round((time.perf_counter() - t2) * 1000, 2)

        if verify:
            t3 = time.perf_counter()
            ver = VerificationService(db).verify_recovery(
                det.incident_id,
                VerificationRequest(
                    samples=[
                        TelemetrySample(timestamp=now, status_code=200, latency_ms=25.0, path="/payments")
                        for _ in range(5)
                    ]
                ),
            )
            verified = ver.verified
            timings["verification"] = round((time.perf_counter() - t3) * 1000, 2)
    except Exception as exc:
        error_msg = str(exc)

    return FaultRunResult(
        fault_name=fault_name,
        run_index=run_index,
        detected=detected,
        root_cause_matched=matched,
        patch_validated=patch_ok,
        verified_resolved=verified,
        error=error_msg,
        stage_timings_ms=timings,
    )


def run_evaluation(
    mode: str = "fake",
    runs: int = 1,
    verify: bool = False,
    output_dir: Path | None = None,
) -> dict[str, object]:
    """Run evaluation across all catalog faults and write JSON + Markdown reports."""
    out_dir = output_dir or (BACKEND_DIR.parent / "eval_results")
    out_dir.mkdir(parents=True, exist_ok=True)
    factory = _sqlite_session_factory()
    model_name = "fake-scripted" if mode == "fake" else get_settings().gemini_model

    all_results: list[FaultRunResult] = []
    for fault_name in FAULT_CATALOG:
        for idx in range(1, runs + 1):
            with factory() as db:
                all_results.append(_run_single_fault(db, fault_name, idx, mode, verify))

    summary: dict[str, dict[str, object]] = {}
    for fault_name in FAULT_CATALOG:
        f_runs = [r for r in all_results if r.fault_name == fault_name]
        successes = sum(1 for r in f_runs if r.detected and r.root_cause_matched and r.patch_validated)
        summary[fault_name] = {
            "runs": len(f_runs),
            "success_rate": round(successes / len(f_runs), 2) if f_runs else 0.0,
        }

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report = {
        "timestamp": ts,
        "mode": mode,
        "model_name": model_name,
        "runs_per_fault": runs,
        "summary": summary,
        "results": [asdict(r) for r in all_results],
    }

    json_path = out_dir / f"eval_{ts}_{mode}.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    md_lines = [
        f"# OpsPilot Evaluation ({mode} | {model_name} | {ts})",
        "",
        "| Fault | Runs | Success Rate |",
        "| :--- | :---: | :---: |",
    ]
    for fault_name, stats in summary.items():
        md_lines.append(f"| `{fault_name}` | {stats['runs']} | {stats['success_rate']:.0%} |")
    md_path = out_dir / f"eval_{ts}_{mode}.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return {"json_path": str(json_path), "md_path": str(md_path), "report": report}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run OpsPilot AI evaluation harness.")
    parser.add_argument("--model", choices=["fake", "live"], default="fake")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    res = run_evaluation(mode=args.model, runs=args.runs, verify=args.verify)
    print(f"Saved: {res['md_path']}")


if __name__ == "__main__":
    main()
