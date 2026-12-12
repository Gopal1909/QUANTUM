"""Integration test for end-to-end ML research demonstration."""

import json
from pathlib import Path

from quantum.ml.demo import run_ml_demo


def test_run_ml_demo_generates_persisted_artifacts_and_metrics(tmp_path: Path):
    out_dir = tmp_path / "ml_demo_output"
    report = run_ml_demo(output_dir=out_dir, seed=42)

    assert report["synthetic"] is True
    assert report["live_execution"] == "UNAVAILABLE"
    assert report["evidence_class"] == "SYNTHETIC_ML_DEMONSTRATION"

    # Verify baseline comparison
    assert "baseline_comparison" in report
    ridge_rmse = report["baseline_comparison"]["ridge"]["rmse"]
    zero_rmse = report["baseline_comparison"]["zero_return"]["rmse"]
    assert ridge_rmse < zero_rmse  # Recovers planted signal

    # Verify noise experiment exists and shows near-zero R2
    assert "pure_noise_experiment" in report
    assert report["pure_noise_experiment"]["r2"] < 0.15

    # Verify safeguards and drift diagnostics
    assert "multiple_testing" in report
    assert "drift_monitoring" in report

    # Verify persisted artifact
    summary_path = out_dir / "ml_demo_summary.json"
    assert summary_path.exists()
    with open(summary_path, encoding="utf-8") as f:
        persisted = json.load(f)
    assert persisted["seed"] == 42
    assert persisted["dataset_hash"] == report["dataset_hash"]
