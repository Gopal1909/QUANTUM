import json
import subprocess
import sys


def test_cli_microstructure_demo():
    cmd = [
        sys.executable,
        "-m",
        "quantum",
        "microstructure-demo",
        "--events",
        "100",
        "--seed",
        "42",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    assert data["result_class"] == "SYNTHETIC_MICROSTRUCTURE_RESEARCH"
    assert "average_spread" in data["summary"]
    assert "realized_volatility" in data["summary"]
    assert "total_ofi" in data["summary"]
