from datetime import datetime
from zoneinfo import ZoneInfo

import pytest


@pytest.mark.parametrize(
    "prices,expected", [([100, 100, 80], 0.2), ([100, 100, 120], 0.0), ([100, 100, 100], 0.0)]
)
def test_mean_reversion_baseline_uses_only_observed_trailing_prices(prices, expected):
    from quantum.strategies.base import MarketBar, StrategyContext
    from quantum.strategies.baselines import ZScoreMeanReversion

    strategy = ZScoreMeanReversion(lookback=3, entry_z=1.0, target_weight=0.2)
    for index, close in enumerate(prices, 1):
        now = datetime(2024, 1, index, 15, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
        context = StrategyContext(as_of=now, cash=10000, equity=10000, positions={})
        if index == 1:
            strategy.initialize(context)
        strategy.on_market_data(
            MarketBar(
                instrument="NSE:SYNTH_A",
                timestamp=now,
                available_at=now,
                open=close,
                high=close,
                low=close,
                close=close,
                volume=10000,
            )
        )
        signals = strategy.generate_signals(context)
        if index < 3:
            assert signals == []
    assert signals[0].target_weight == expected


def test_reinitialized_momentum_drops_history_and_rejects_duplicate_bars():
    from quantum.strategies.base import MarketBar, StrategyContext
    from quantum.strategies.baselines import TimeSeriesMomentum

    now = datetime(2024, 1, 1, tzinfo=ZoneInfo("Asia/Kolkata"))
    context = StrategyContext(as_of=now, cash=10000, equity=10000, positions={})
    bar = MarketBar(
        instrument="NSE:SYNTH_A",
        timestamp=now,
        available_at=now,
        open=100,
        high=100,
        low=100,
        close=100,
        volume=10000,
    )
    strategy = TimeSeriesMomentum(lookback=2)
    strategy.initialize(context)
    strategy.on_market_data(bar)
    with pytest.raises(ValueError):
        strategy.on_market_data(bar)
    strategy.shutdown()
    strategy.initialize(context)
    assert strategy.generate_signals(context) == []


def test_signals_cannot_be_sized_using_an_earlier_context():
    from quantum.strategies.base import MarketBar, Signal, StrategyContext
    from quantum.strategies.baselines import TimeSeriesMomentum

    early = datetime(2024, 1, 1, tzinfo=ZoneInfo("Asia/Kolkata"))
    later = datetime(2024, 1, 2, tzinfo=ZoneInfo("Asia/Kolkata"))
    context = StrategyContext(as_of=early, cash=10000, equity=10000, positions={})
    strategy = TimeSeriesMomentum(lookback=2)
    strategy.initialize(context)
    strategy.on_market_data(
        MarketBar(
            instrument="NSE:SYNTH_A",
            timestamp=later,
            available_at=later,
            open=100,
            high=100,
            low=100,
            close=100,
            volume=1000,
        )
    )
    signal = Signal(instrument="NSE:SYNTH_A", timestamp=early, target_weight=0.1)
    with pytest.raises(ValueError):
        strategy.calculate_position_size(signal, context)
