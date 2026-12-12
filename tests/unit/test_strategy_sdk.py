from datetime import datetime
from zoneinfo import ZoneInfo

import pytest


def stamp(day=1):
    return datetime(2024, 1, day, 15, 30, tzinfo=ZoneInfo("Asia/Kolkata"))


def test_strategy_context_snapshots_positions_without_execution_authority():
    from quantum.strategies.base import StrategyContext

    positions = {"NSE:SYNTH_A": 10}
    context = StrategyContext(as_of=stamp(), cash=1000, equity=2000, positions=positions)
    positions["NSE:SYNTH_A"] = 999
    assert context.positions["NSE:SYNTH_A"] == 10
    with pytest.raises(TypeError):
        context.positions["NSE:SYNTH_A"] = 20
    assert not hasattr(context, "broker")
    assert not hasattr(context, "risk")


def test_signal_and_bar_records_refuse_invalid_information():
    from quantum.strategies.base import MarketBar, Signal

    with pytest.raises(ValueError):
        Signal(instrument="NSE:SYNTH_A", timestamp=stamp(), target_weight=1.5)
    with pytest.raises(ValueError):
        Signal(instrument="NSE:SYNTH_A", timestamp=datetime(2024, 1, 1), target_weight=0.1)
    with pytest.raises(ValueError):
        MarketBar(
            instrument="NSE:SYNTH_A",
            timestamp=stamp(),
            available_at=stamp(),
            open=100,
            high=90,
            low=99,
            close=101,
            volume=1000,
        )


def test_strategy_lifecycle_momentum_signal_and_orders_have_no_same_bar_fill():
    from quantum.strategies.base import MarketBar, StrategyContext
    from quantum.strategies.baselines import TimeSeriesMomentum

    strategy = TimeSeriesMomentum(lookback=2, target_weight=0.2)
    context = StrategyContext(as_of=stamp(), cash=10000, equity=10000, positions={})
    strategy.initialize(context)
    for day, close in [(1, 100), (2, 101), (3, 105)]:
        context = StrategyContext(as_of=stamp(day), cash=10000, equity=10000, positions={})
        bar = MarketBar(
            instrument="NSE:SYNTH_A",
            timestamp=stamp(day),
            available_at=stamp(day),
            open=close,
            high=close,
            low=close,
            close=close,
            volume=10000,
        )
        strategy.on_market_data(bar)
        signals = strategy.generate_signals(context)
        if day < 3:
            assert signals == []
    assert signals[0].target_weight == 0.2
    assert strategy.calculate_position_size(signals[0], context) == 19
    orders = strategy.generate_orders(signals, context)
    assert len(orders) == 1
    assert orders[0].quantity == 19
    assert orders[0].submitted_at == stamp(3)
    assert orders[0].side.value == "BUY"
    assert not hasattr(strategy, "broker")
    assert strategy.generate_orders(signals, context) == []  # one decision per timestamp
    strategy.on_order_update({"order_id": orders[0].order_id, "status": "ACKNOWLEDGED"})
    strategy.on_fill({"order_id": orders[0].order_id, "quantity": 19})
    strategy.on_risk_event({"reason": "kill"})
    assert strategy.generate_orders(signals, context) == []
    strategy.shutdown()
    with pytest.raises(RuntimeError):
        strategy.on_market_data(bar)
