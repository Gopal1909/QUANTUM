"""Integration test for quantum options-demo CLI command."""

import json
import subprocess
import sys
from pathlib import Path


def test_cli_options_demo_executes_successfully(tmp_path: Path):
    out_dir = tmp_path / "cli_options_demo"
    invocation = [
        sys.executable,
        "-m",
        "quantum",
        "options-demo",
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
    assert report["pricing_convergence"]["bsm_price"] > 0
    assert (out_dir / "options_demo_summary.json").exists()
