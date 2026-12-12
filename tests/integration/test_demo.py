import json
import subprocess
import sys


def test_demo_command_runs_offline_pipeline_and_verifies_persisted_targets(tmp_path):
    from quantum.data import DatasetStore
    from quantum.research.experiments import ExperimentTracker

    output = tmp_path / "demo"
    command = [sys.executable, "-m", "quantum", "demo", "--output", str(output)]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    summary = json.loads(result.stdout)
    assert summary["result_class"] == "SYNTHETIC_SIMULATION"
    assert summary["live_execution"] == "UNAVAILABLE"
    assert summary["rows"] == 160
    assert summary["fill_count"] > 0
    assert summary["verification"] == "PERSISTED_TARGETS_READ_BACK"
    assert len(DatasetStore(output / "data").read(summary["dataset_version"]).frame) == 160
    runs = ExperimentTracker(output / "experiments.sqlite").list_runs()
    assert len(runs) == 2
    saved = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    assert saved == summary
    second = subprocess.run(command, capture_output=True, text=True)
    assert second.returncode != 0
    assert "Refusing to overwrite" in second.stderr
    assert json.loads((output / "summary.json").read_text(encoding="utf-8")) == summary
