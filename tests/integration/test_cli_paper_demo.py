"""Integration test for quantum paper-demo CLI command."""

import json
import subprocess
import sys
from pathlib import Path


def test_cli_paper_demo_executes_successfully(tmp_path: Path):
    out_dir = tmp_path / "cli_paper_demo"
    invocation = [
        sys.executable,
        "-m",
        "quantum",
        "paper-demo",
        "--output",
        str(out_dir),
        "--steps",
        "30",
        "--seed",
        "42",
    ]
    result = subprocess.run(invocation, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr

    report = json.loads(result.stdout)
    assert report["synthetic"] is True
    assert report["live_execution"] == "UNAVAILABLE"
    assert report["is_reconciled"] is True
    assert (out_dir / "paper_demo_summary.json").exists()
    assert (out_dir / "paper_events.jsonl").exists()
