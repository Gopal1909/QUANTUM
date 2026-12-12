import json
import subprocess
import sys


def test_research_runner_records_dataset_code_parameters_and_real_analysis(tmp_path):
    from quantum.data import DatasetStore, generate_synthetic
    from quantum.research.experiments import ExperimentTracker
    from quantum.research.runner import run_research

    store = DatasetStore(tmp_path / "data")
    version = store.write(generate_synthetic(periods=35, seed=13))
    tracker = ExperimentTracker(tmp_path / "experiments.sqlite")
    report = run_research(store, version, tracker, strategy_name="momentum", lookback=5, seed=13)
    assert report["result_class"] == "SYNTHETIC_SIMULATION"
    assert report["evaluation"] == "SIGNALS_ONLY_NO_EXECUTION"
    assert report["rows"] == 70
    assert report["signal_count"] == 60
    assert len(report["statistics"]) == 2
    assert "pnl" not in report
    record = tracker.get(report["run_id"])["experiment"]
    assert record["dataset_version"] == version
    assert record["parameters"]["lookback"] == 5
    assert record["code_version"]
    assert record["costs"]["status"] == "NOT_APPLICABLE_SIGNALS_ONLY"
    assert record["validation"]["chronological"] is True


def test_research_cli_is_offline_and_lists_persisted_experiments(tmp_path):
    from quantum.data import DatasetStore, generate_synthetic

    store_path = tmp_path / "data"
    store = DatasetStore(store_path)
    version = store.write(generate_synthetic(periods=30))
    tracker_path = tmp_path / "runs.sqlite"
    command = [
        sys.executable,
        "-m",
        "quantum",
        "research",
        "--store",
        str(store_path),
        "--version",
        version,
        "--tracker",
        str(tracker_path),
        "--lookback",
        "5",
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    summary = json.loads(result.stdout)
    result = subprocess.run(
        [sys.executable, "-m", "quantum", "experiments", "--tracker", str(tracker_path)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    records = json.loads(result.stdout)
    assert len(records) == 1
    assert records[0]["run_id"] == summary["run_id"]
