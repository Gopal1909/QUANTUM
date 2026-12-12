import json
import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    "command,flags,key",
    [
        ("options-iv", ["--price", "10.450583572185572"], "volatility"),
        ("options-greeks", ["--volatility", ".2"], "delta"),
    ],
)
def test_options_numerical_cli(command, flags, key):
    invocation = [
        sys.executable,
        "-m",
        "quantum",
        command,
        "--spot",
        "100",
        "--strike",
        "100",
        "--time",
        "1",
        "--rate",
        ".05",
        *flags,
    ]
    result = subprocess.run(invocation, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["model"] == "EUROPEAN_BSM"
    assert report["result_class"] == "MATHEMATICAL_MODEL"
    assert report["live_execution"] == "UNAVAILABLE"
    assert key in report
    if command == "options-iv":
        assert report["volatility"] == pytest.approx(0.2, abs=1e-9)
        assert report["converged"]
    else:
        assert report["delta"] == pytest.approx(0.6368306511756191)
        assert report["units"]["theta"] == "per year of time passage"
