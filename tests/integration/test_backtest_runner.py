import json
import subprocess
import sys


def test_backtest_cli_returns_real_simulated_fills_and_persisted_run(tmp_path):
    from quantum.data import DatasetStore, generate_synthetic
    from quantum.research.experiments import ExperimentTracker

    root = tmp_path / "data"
    version = DatasetStore(root).write(generate_synthetic(periods=50, seed=17))
    tracker = tmp_path / "runs.sqlite"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "quantum",
            "backtest",
            "--store",
            str(root),
            "--version",
            version,
            "--tracker",
            str(tracker),
            "--lookback",
            "5",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["result_class"] == "SYNTHETIC_SIMULATION"
    assert report["metrics"]["fill_count"] > 0
    assert report["cost_schedule"]["synthetic"] is True
    assert report["execution_model"] == "NEXT_COMPLETED_CLOSE_NO_INTRABAR_PATH"
    stored = ExperimentTracker(tracker).get(report["run_id"])
    assert stored["experiment"]["results"]["metrics"] == report["metrics"]
    assert stored["experiment"]["costs"]["synthetic"] is True


def test_walk_forward_runs_disjoint_holdouts_with_no_parameter_search(tmp_path):
    from quantum.backtesting.validation import walk_forward
    from quantum.data import generate_synthetic

    result = walk_forward(
        generate_synthetic(periods=65, seed=3), lookback=5, train_size=25, test_size=10, gap=2
    )
    assert result["selection"] == "FIXED_PARAMETERS_NO_SEARCH"
    assert len(result["folds"]) == 3
    for fold in result["folds"]:
        assert fold["train_end"] < fold["test_start"]
        assert fold["metrics"]["result_class"] == "SYNTHETIC_SIMULATION"
    starts = [fold["test_start"] for fold in result["folds"]]
    assert starts == sorted(set(starts))
    assert result["limitations"]
