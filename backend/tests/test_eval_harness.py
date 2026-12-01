"""Tests for Phase 3H: Evaluation Harness."""

from pathlib import Path
from unittest.mock import patch

from scripts.run_eval import matches_ground_truth, run_evaluation


def test_matches_ground_truth() -> None:
    """Ground-truth matching succeeds on expected keywords and fails otherwise."""
    assert matches_ground_truth("AttributeError on customer_tier", ["customer_tier", "none"]) is True
    assert matches_ground_truth("Unrelated network timeout", ["customer_tier", "none"]) is False


def test_eval_runner_fake_mode_end_to_end(tmp_path: Path) -> None:
    """Fake-mode evaluation runs end-to-end on SQLite and writes JSON + Markdown."""
    res = run_evaluation(mode="fake", runs=1, verify=True, output_dir=tmp_path)
    assert Path(res["json_path"]).is_file()
    assert Path(res["md_path"]).is_file()
    report = res["report"]
    assert report["mode"] == "fake"
    assert len(report["results"]) == 4
    assert all(r["detected"] and r["root_cause_matched"] and r["patch_validated"] for r in report["results"])


def test_eval_runner_records_failed_stage_without_crashing(tmp_path: Path) -> None:
    """A failing stage is recorded in result.error without crashing the runner."""
    with patch(
        "scripts.run_eval.DetectionService.evaluate",
        side_effect=RuntimeError("simulated detection failure"),
    ):
        res = run_evaluation(mode="fake", runs=1, verify=False, output_dir=tmp_path)
    results = res["report"]["results"]
    assert len(results) == 4
    assert all(r["detected"] is False and "simulated detection failure" in r["error"] for r in results)
