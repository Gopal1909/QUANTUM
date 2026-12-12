import json
import subprocess
import sys

import pytest


def test_options_price_cli_exercises_bsm_and_input_refusal():
    command = [
        sys.executable,
        "-m",
        "quantum",
        "options-price",
        "--spot",
        "100",
        "--strike",
        "100",
        "--time",
        "1",
        "--rate",
        "0.05",
        "--volatility",
        "0.2",
        "--type",
        "CALL",
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["theoretical_price"] == pytest.approx(10.450583572185565)
    assert data["result_class"] == "MATHEMATICAL_MODEL"
    assert data["live_execution"] == "UNAVAILABLE"
    bad = subprocess.run(command + ["--spot", "-1"], capture_output=True, text=True)
    assert bad.returncode == 2
    assert "spot" in bad.stderr and "nonnegative" in bad.stderr
