"""Real-module integration checks for persisted failed research and order rejection."""

import pytest

from quantum.data import DatasetStore, generate_synthetic
from quantum.research.experiments import ExperimentTracker


def test_backtest_failure_is_persisted_not_lost_or_reported_as_success(tmp_path, monkeypatch):
    from quantum.backtesting.engine import BacktestEngine
    from quantum.backtesting.runner import run_backtest

    store = DatasetStore(tmp_path / "data")
    version = store.write(generate_synthetic(periods=30))
    tracker = ExperimentTracker(tmp_path / "runs.sqlite")

    def failure(self, batch, strategy):
        raise ValueError("explicit injected engine failure")

    monkeypatch.setattr(BacktestEngine, "run", failure)
    with pytest.raises(ValueError, match="injected engine failure"):
        run_backtest(store, version, tracker, lookback=5)
    records = tracker.list_runs()
    assert len(records) == 1
    assert records[0]["status"] == "FAILED"
    assert "explicit injected engine failure" in records[0]["error"]
    assert records[0]["experiment"]["dataset_version"] == version


def test_default_backtest_service_refuses_real_data_with_fictional_fees(tmp_path):
    from quantum.backtesting.runner import run_backtest
    from quantum.data import DataBatch, Provenance

    synthetic = generate_synthetic(periods=30)
    values = synthetic.provenance.model_dump()
    values.update(source="supplied_test_fixture", synthetic=False, license="TEST_ONLY_NOT_LIVE")
    raw = DataBatch(synthetic.frame, Provenance.model_validate(values))
    store = DatasetStore(tmp_path / "data")
    version = store.write(raw)
    tracker = ExperimentTracker(tmp_path / "runs.sqlite")
    with pytest.raises(ValueError, match="Real historical data requires"):
        run_backtest(store, version, tracker, lookback=5)
    assert tracker.list_runs() == []
