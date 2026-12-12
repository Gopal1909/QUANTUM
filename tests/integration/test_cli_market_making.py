import json
import subprocess
import sys


def test_cli_market_making_demo_and_no_overwrite(tmp_path):
    output = tmp_path / "mm"
    command = [
        sys.executable,
        "-m",
        "quantum",
        "market-making-demo",
        "--output",
        str(output),
        "--steps",
        "12",
        "--seed",
        "42",
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["synthetic"] is True
    assert report["result_class"] == "SYNTHETIC_SIMULATION"
    assert (output / "report.html").is_file()
    second = subprocess.run(command, capture_output=True, text=True)
    assert second.returncode == 2
    assert "refusing overwrite" in second.stderr
