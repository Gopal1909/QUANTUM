from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from quantum.strategies.base import MarketBar, StrategyContext

BASE_DATE = datetime(2024, 1, 1, 15, 30, tzinfo=ZoneInfo("Asia/Kolkata"))


def make_context(day, cash=10000, equity=10000, positions=None):
    now = BASE_DATE + timedelta(days=day - 1)
    return StrategyContext(as_of=now, cash=cash, equity=equity, positions=positions or {})


def make_bar(symbol, day, close):
    now = BASE_DATE + timedelta(days=day - 1)
    return MarketBar(
        instrument=symbol,
        timestamp=now,
        available_at=now,
        open=float(close),
        high=float(close * 1.01),
        low=float(close * 0.99),
        close=float(close),
        volume=10000,
    )


def test_basic_pairs_trading_strategy_signals_and_rotation():
    from quantum.strategies.stat_arb.strategies import BasicPairsTradingStrategy

    strat = BasicPairsTradingStrategy(
        asset_a="NSE:SYNTH_A",
        asset_b="NSE:SYNTH_B",
        hedge_ratio=1.0,
        lookback=5,
        entry_z=1.5,
        exit_z=0.5,
        target_weight=0.2,
    )

    ctx0 = make_context(1)
    strat.initialize(ctx0)

    # 5 warmup days where A and B are both 100
    for day in range(1, 6):
        ctx = make_context(day)
        strat.on_market_data(make_bar("NSE:SYNTH_A", day, 100))
        strat.on_market_data(make_bar("NSE:SYNTH_B", day, 100))
        signals = strat.generate_signals(ctx)
        # Warmup: no signal
        assert signals == []

    # Day 6: A drops to 90, B stays 100 -> spread A - B drops to -10 -> z <= -1.5
    ctx6 = make_context(6)
    strat.on_market_data(make_bar("NSE:SYNTH_A", 6, 90))
    strat.on_market_data(make_bar("NSE:SYNTH_B", 6, 100))
    signals = strat.generate_signals(ctx6)
    assert len(signals) == 2
    sig_map = {s.instrument: s.target_weight for s in signals}
    # Long asset A (cheap), flat asset B
    assert sig_map["NSE:SYNTH_A"] == 0.2
    assert sig_map["NSE:SYNTH_B"] == 0.0

    # Orders should buy Asset A
    orders = strat.generate_orders(signals, ctx6)
    assert len(orders) == 1
    assert orders[0].instrument == "NSE:SYNTH_A"
    assert orders[0].side.value == "BUY"


def test_rolling_hedge_ratio_pairs_strategy():
    from quantum.strategies.stat_arb.strategies import RollingHedgeRatioPairsStrategy

    strat = RollingHedgeRatioPairsStrategy(
        asset_a="NSE:SYNTH_A",
        asset_b="NSE:SYNTH_B",
        lookback=5,
        window=5,
        entry_z=1.5,
        exit_z=0.5,
        target_weight=0.2,
    )
    strat.initialize(make_context(1))

    # Feed data with beta ~= 2.0
    for day in range(1, 8):
        ctx = make_context(day)
        price_b = 50.0 + day
        price_a = 2.0 * price_b  # perfect beta=2
        strat.on_market_data(make_bar("NSE:SYNTH_A", day, price_a))
        strat.on_market_data(make_bar("NSE:SYNTH_B", day, price_b))
        strat.generate_signals(ctx)

    assert strat.current_hedge_ratio == pytest.approx(2.0, abs=0.1)


def test_multi_pair_portfolio_strategy():
    from quantum.strategies.stat_arb.strategies import MultiPairPortfolioStrategy

    pairs = [
        ("NSE:SYNTH_A", "NSE:SYNTH_B"),
        ("NSE:SYNTH_C", "NSE:SYNTH_D"),
    ]
    strat = MultiPairPortfolioStrategy(pairs=pairs, lookback=5, entry_z=1.5, target_weight=0.4)
    strat.initialize(make_context(1))

    # Feed 5 days warmup
    for day in range(1, 6):
        ctx = make_context(day)
        for sym in ["NSE:SYNTH_A", "NSE:SYNTH_B", "NSE:SYNTH_C", "NSE:SYNTH_D"]:
            strat.on_market_data(make_bar(sym, day, 100))
        strat.generate_signals(ctx)

    # Day 6: Pair 1 diverges (A cheap), Pair 2 normal
    ctx6 = make_context(6)
    strat.on_market_data(make_bar("NSE:SYNTH_A", 6, 85))
    strat.on_market_data(make_bar("NSE:SYNTH_B", 6, 100))
    strat.on_market_data(make_bar("NSE:SYNTH_C", 6, 100))
    strat.on_market_data(make_bar("NSE:SYNTH_D", 6, 100))
    signals = strat.generate_signals(ctx6)

    # Should allocate weight to Asset A (target_weight / 2 = 0.2)
    sig_map = {s.instrument: s.target_weight for s in signals}
    assert sig_map["NSE:SYNTH_A"] == pytest.approx(0.2)
    assert sig_map["NSE:SYNTH_B"] == 0.0


def test_cointegration_pairs_strategy_breakdown():
    from quantum.strategies.stat_arb.strategies import CointegrationPairsStrategy

    strat = CointegrationPairsStrategy(
        asset_a="NSE:SYNTH_A",
        asset_b="NSE:SYNTH_B",
        lookback=5,
        recompute_window=30,
        max_coint_pvalue=0.05,
    )
    strat.initialize(make_context(1))

    # Feed 35 days where A and B are independent random walks (not cointegrated, p-value high)
    rng = np.random.default_rng(99)
    rw_a = 100.0 + np.cumsum(rng.normal(0, 1, 35))
    rw_b = 100.0 + np.cumsum(rng.normal(0, 1, 35))
    for day in range(1, 35):
        ctx = make_context(day)
        strat.on_market_data(make_bar("NSE:SYNTH_A", day, rw_a[day - 1]))
        strat.on_market_data(make_bar("NSE:SYNTH_B", day, rw_b[day - 1]))
        signals = strat.generate_signals(ctx)

    # Cointegration should fail -> weights forced to 0.0
    assert len(signals) == 2
    assert all(s.target_weight == 0.0 for s in signals)
    assert "cointegration_breakdown" in signals[0].reason
