"""Integration test for end-to-end paper trading demonstration pipeline."""

import json
from pathlib import Path

from quantum.paper.demo import run_paper_demo


def test_run_paper_demo_generates_persisted_artifacts_and_reconciliation(tmp_path: Path):
    out_dir = tmp_path / "paper_demo_output"
    report = run_paper_demo(output_dir=out_dir, steps=30, seed=42)

    assert report["synthetic"] is True
    assert report["live_execution"] == "UNAVAILABLE"
    assert report["evidence_class"] == "REAL_FEED_PAPER_TRADING"
    assert report["is_reconciled"] is True
    assert report["discrepancy_count"] == 0
    assert report["fills_count"] > 0
    assert report["nav"] > 0

    # Verify persisted artifacts
    summary_path = out_dir / "paper_demo_summary.json"
    tape_path = out_dir / "paper_events.jsonl"
    assert summary_path.exists()
    assert tape_path.exists()

    with open(summary_path, encoding="utf-8") as f:
        persisted = json.load(f)
    assert persisted["seed"] == 42
    assert persisted["is_reconciled"] is True
