from datetime import datetime
from zoneinfo import ZoneInfo

import pytest


def metadata():
    return dict(
        strategy_name="time_series_momentum",
        code_version="abc123",
        code_dirty=True,
        dataset_version="v1_" + "a" * 64,
        parameters={"lookback": 20},
        start=datetime(2024, 1, 1, tzinfo=ZoneInfo("Asia/Kolkata")),
        end=datetime(2024, 3, 1, tzinfo=ZoneInfo("Asia/Kolkata")),
        seed=42,
        costs={"schedule": "SYNTHETIC_ONLY", "basis_points": 10},
        result_class="SYNTHETIC_SIMULATION",
        results={"signal_count": 0},
        validation={"lookahead_check": "passed"},
        notes="No edge claimed",
    )


def test_experiment_round_trip_records_success_and_failure(tmp_path):
    from quantum.research.experiments import Experiment, ExperimentTracker

    tracker = ExperimentTracker(tmp_path / "experiments.sqlite")
    experiment = Experiment(**metadata())
    key = tracker.record(experiment)
    restored = tracker.get(key)
    assert restored["experiment"]["strategy_name"] == "time_series_momentum"
    assert restored["experiment"]["seed"] == 42
    assert restored["experiment"]["code_dirty"] is True
    assert restored["status"] == "COMPLETED"
    failed = tracker.record(Experiment(**metadata()), status="FAILED", error="insufficient sample")
    assert tracker.get(failed)["error"] == "insufficient sample"
    assert len(tracker.list_runs()) == 2


@pytest.mark.parametrize(
    "change",
    [
        {"dataset_version": "latest"},
        {"seed": -1},
        {"start": datetime(2024, 1, 1)},
        {"result_class": "LIVE_TRADING"},
        {"results": {"Sharpe": float("nan")}},
        {"end": datetime(2023, 1, 1, tzinfo=ZoneInfo("Asia/Kolkata"))},
    ],
)
def test_experiment_requires_complete_finite_causal_metadata(change):
    from quantum.research.experiments import Experiment

    fields = metadata()
    fields.update(change)
    with pytest.raises(ValueError):
        Experiment(**fields)
