"""Regressions for atomic strategy batches and explicit research parameters."""

from copy import deepcopy
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from quantum.execution.models import Order, Side
from quantum.strategies.base import MarketBar, Signal, StrategyContext
from quantum.strategies.baselines import TimeSeriesMomentum

INSTRUMENT_A = "NSE:SYNTH_A"
INSTRUMENT_B = "NSE:SYNTH_B"
NOW = datetime(2024, 1, 1, 15, 30, tzinfo=ZoneInfo("Asia/Kolkata"))


@pytest.fixture
def prepared_strategy():
    context = StrategyContext(as_of=NOW, cash=10000, equity=10000, positions={})
    strategy = TimeSeriesMomentum(lookback=2)
    strategy.initialize(context)
    for instrument in (INSTRUMENT_A, INSTRUMENT_B):
        strategy.on_market_data(
            MarketBar(
                instrument=instrument,
                timestamp=NOW,
                available_at=NOW,
                open=100.0,
                high=100.0,
                low=100.0,
                close=100.0,
                volume=1000,
            )
        )
    return strategy, context


def expected_order(instrument, sequence):
    return Order(
        order_id=f"time_series_momentum-{sequence:08d}",
        strategy="time_series_momentum",
        instrument=instrument,
        side=Side.BUY,
        quantity=10,
        submitted_at=NOW,
    )


@pytest.mark.parametrize("prior_success", [False, True])
@pytest.mark.parametrize("duplicate_prefix", [False, True])
def test_invalid_batch_preserves_state_and_exact_retry_order(
    prepared_strategy, prior_success, duplicate_prefix
):
    strategy, context = prepared_strategy
    prior_signal = Signal(instrument=INSTRUMENT_B, timestamp=NOW, target_weight=0.1)
    if prior_success:
        assert strategy.generate_orders([prior_signal], context) == [
            expected_order(INSTRUMENT_B, 1)
        ]
    state_before = deepcopy(strategy.__dict__)
    valid = Signal(instrument=INSTRUMENT_A, timestamp=NOW, target_weight=0.1)
    invalid = Signal(instrument=INSTRUMENT_A, timestamp=NOW + timedelta(days=1), target_weight=0.1)
    signals = [valid, valid, invalid] if duplicate_prefix else [valid, invalid]

    with pytest.raises(ValueError, match="Signal or bar not available at decision time"):
        strategy.generate_orders(signals, context)

    assert strategy.__dict__ == state_before
    assert strategy.generate_orders([valid], context) == [
        expected_order(INSTRUMENT_A, 2 if prior_success else 1)
    ]
    assert strategy.generate_orders([valid], context) == []
    if prior_success:
        assert strategy.generate_orders([prior_signal], context) == []


def test_invalid_batch_does_not_consume_a_zero_delta_decision(prepared_strategy):
    strategy, context = prepared_strategy
    flat = Signal(instrument=INSTRUMENT_A, timestamp=NOW, target_weight=0.0)
    invalid = Signal(instrument=INSTRUMENT_A, timestamp=NOW + timedelta(days=1), target_weight=0.1)
    state_before = deepcopy(strategy.__dict__)

    with pytest.raises(ValueError, match="Signal or bar not available at decision time"):
        strategy.generate_orders([flat, invalid], context)

    assert strategy.__dict__ == state_before
    assert strategy.generate_orders([flat], context) == []
    changed_duplicate = flat.model_copy(update={"target_weight": 0.1})
    assert strategy.generate_orders([changed_duplicate], context) == []
    next_signal = Signal(instrument=INSTRUMENT_B, timestamp=NOW, target_weight=0.1)
    assert strategy.generate_orders([next_signal], context) == [expected_order(INSTRUMENT_B, 1)]


def test_valid_batch_keeps_first_duplicate_decision_and_contiguous_ids(prepared_strategy):
    strategy, context = prepared_strategy
    first = Signal(instrument=INSTRUMENT_A, timestamp=NOW, target_weight=0.1)
    changed_duplicate = first.model_copy(update={"target_weight": 0.2})
    second = Signal(instrument=INSTRUMENT_B, timestamp=NOW, target_weight=0.1)
    signals = [first, changed_duplicate, first, second, second]

    assert strategy.generate_orders(signals, context) == [
        expected_order(INSTRUMENT_A, 1),
        expected_order(INSTRUMENT_B, 2),
    ]
    state_after = deepcopy(strategy.__dict__)
    assert strategy.generate_orders(signals, context) == []
    assert strategy.__dict__ == state_after


@pytest.mark.parametrize(
    "strategy_name,parameters",
    [
        ("momentum", {"lookback": 3, "target_weight": 0.1}),
        ("mean_reversion", {"lookback": 3, "target_weight": 0.1, "entry_z": 1.5}),
    ],
)
def test_research_records_all_baseline_parameters(tmp_path, strategy_name, parameters):
    from quantum.data import DatasetStore, generate_synthetic
    from quantum.research.experiments import ExperimentTracker
    from quantum.research.runner import run_research

    store = DatasetStore(tmp_path / "data")
    version = store.write(generate_synthetic(periods=8, seed=13))
    tracker = ExperimentTracker(tmp_path / "experiments.sqlite")

    report = run_research(store, version, tracker, strategy_name=strategy_name, lookback=3, seed=13)

    record = tracker.get(report["run_id"])
    assert record["status"] == "COMPLETED"
    assert report["signal_count"] > 0
    assert record["experiment"]["parameters"] == parameters
