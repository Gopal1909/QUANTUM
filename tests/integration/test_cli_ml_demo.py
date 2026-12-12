"""Integration test for quantum ml-demo CLI command."""

import json
import subprocess
import sys
from pathlib import Path


def test_cli_ml_demo_executes_successfully(tmp_path: Path):
    out_dir = tmp_path / "cli_ml_demo"
    invocation = [
        sys.executable,
        "-m",
        "quantum",
        "ml-demo",
        "--output",
        str(out_dir),
        "--seed",
        "42",
    ]
    result = subprocess.run(invocation, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr

    report = json.loads(result.stdout)
    assert report["synthetic"] is True
    assert report["live_execution"] == "UNAVAILABLE"
    assert report["baseline_comparison"]["ridge"]["rmse"] > 0
    assert (out_dir / "ml_demo_summary.json").exists()
