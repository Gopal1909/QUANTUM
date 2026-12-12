import json
import subprocess
import sys


def test_doctor_reports_versions_and_live_unavailable():
    result = subprocess.run(
        [sys.executable, "-m", "quantum", "doctor"], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["live_execution"] == "UNAVAILABLE"
    assert report["python"]
    assert "duckdb" in report["dependencies"]


def test_check_config_rejects_live(tmp_path):
    path = tmp_path / "live.toml"
    path.write_text('mode="LIVE"\n', encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "quantum", "check-config", str(path)], capture_output=True, text=True
    )
    assert result.returncode != 0
    assert "error" in result.stderr.lower()
    assert "Traceback" not in result.stderr
