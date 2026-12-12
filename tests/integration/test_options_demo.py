"""Integration test for end-to-end options research demonstration."""

import json
from pathlib import Path

from quantum.research.options.demo import run_options_demo


def test_run_options_demo_generates_persisted_artifacts_and_metrics(tmp_path: Path):
    output_dir = tmp_path / "options_demo_output"
    report = run_options_demo(output_dir=output_dir, seed=42)

    assert report["synthetic"] is True
    assert report["live_execution"] == "UNAVAILABLE"
    assert report["evidence_class"] == "SYNTHETIC_RESEARCH_DEMONSTRATION"
    assert "pricing_convergence" in report
    assert "volatility_surface" in report
    assert "hedging_simulation" in report
    assert "stress_testing" in report

    # Verify persisted artifact
    summary_path = output_dir / "options_demo_summary.json"
    assert summary_path.exists()
    with open(summary_path, encoding="utf-8") as f:
        persisted = json.load(f)
    assert persisted["seed"] == 42
    assert persisted["hedging_simulation"]["nav"] > 0
