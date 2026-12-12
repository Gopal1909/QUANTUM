from datetime import datetime
from zoneinfo import ZoneInfo

import pytest


@pytest.mark.parametrize(
    "changes",
    [
        {"order_type": "LIMIT", "limit_price": True},
        {"order_type": "STOP", "stop_price": True},
        {"submitted_at": 0},
    ],
)
def test_order_rejects_implicit_boolean_prices_and_unitless_epoch(changes):
    from quantum.execution.models import Order

    values = dict(
        order_id="literal",
        strategy="baseline",
        instrument="NSE:SYNTH_A",
        side="BUY",
        quantity=1,
        submitted_at=datetime(2024, 1, 1, tzinfo=ZoneInfo("Asia/Kolkata")),
    )
    values.update(changes)
    with pytest.raises(ValueError):
        Order.model_validate(values)


def test_strategy_cannot_size_a_previous_bar_as_if_it_were_current():
    from quantum.strategies.base import MarketBar, Signal, StrategyContext
    from quantum.strategies.baselines import TimeSeriesMomentum

    early = datetime(2024, 1, 1, 15, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
    later = datetime(2024, 1, 2, 15, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
    strategy = TimeSeriesMomentum(lookback=2)
    strategy.initialize(StrategyContext(early, 10000, 10000, {}))
    strategy.on_market_data(
        MarketBar(
            instrument="NSE:SYNTH_A",
            timestamp=early,
            available_at=early,
            open=100,
            high=100,
            low=100,
            close=100,
            volume=100,
        )
    )
    with pytest.raises(ValueError, match="current|stale"):
        strategy.calculate_position_size(
            Signal(instrument="NSE:SYNTH_A", timestamp=later, target_weight=0.1),
            StrategyContext(later, 10000, 10000, {}),
        )
