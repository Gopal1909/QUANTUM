from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from quantum.research.microstructure.models import AggressorSide

KOLKATA = ZoneInfo("Asia/Kolkata")


def make_times(n: int, step_seconds: float = 1.0) -> list[datetime]:
    base = datetime(2024, 1, 1, 9, 15, 0, tzinfo=KOLKATA)
    return [base + timedelta(seconds=i * step_seconds) for i in range(n)]


def test_realized_volatility_and_noise_diagnostics():
    from quantum.research.microstructure.volatility import (
        calculate_microstructure_noise,
        calculate_realized_volatility,
    )

    # 100 observations of mid-prices with small random walk
    rng = np.random.default_rng(42)
    prices = 100.0 + np.cumsum(rng.normal(0, 0.05, 100))

    rv = calculate_realized_volatility(prices)
    assert rv["realized_volatility"] > 0
    assert rv["n_returns"] == 99

    # Add bid-ask bounce: alternating noise causing negative autocorrelation
    bounce = np.array([0.05 if i % 2 == 0 else -0.05 for i in range(100)])
    bouncy_prices = prices + bounce
    noise = calculate_microstructure_noise(bouncy_prices)
    assert noise["autocorrelation_lag_1"] < 0  # Bid-ask bounce negative autocorrelation


def test_price_impact_and_kyle_lambda():
    from quantum.research.microstructure.impact import (
        calculate_kyle_lambda,
        calculate_order_book_slope,
        decompose_price_impact,
    )
    from quantum.research.microstructure.models import PriceLevel

    # Book slope test
    bids = [
        PriceLevel(price=100.0, size=100.0),
        PriceLevel(price=99.0, size=200.0),
        PriceLevel(price=98.0, size=300.0),
    ]
    # Price difference from best bid: 1.0 at level 2, 2.0 at level 3
    # Cumulative depth: 100, 300, 600
    slope = calculate_order_book_slope(bids)
    assert slope > 0

    # Decompose impact: Trade at 100.5 (BUY), pre-mid 100.0, post-mid after 5s is 100.3
    # Temporary impact = P_fill - M_tau = 100.5 - 100.3 = 0.2
    # Permanent impact = M_tau - M_pre = 100.3 - 100.0 = 0.3
    decomp = decompose_price_impact(
        fill_price=100.5,
        pre_mid=100.0,
        post_mid=100.3,
        side=AggressorSide.BUY,
    )
    assert decomp["temporary_impact"] == pytest.approx(0.2)
    assert decomp["permanent_impact"] == pytest.approx(0.3)
    assert decomp["total_impact"] == pytest.approx(0.5)

    # Kyle's lambda test
    signed_vols = [100.0, -50.0, 200.0, -150.0, 80.0]
    price_changes = [0.10, -0.05, 0.22, -0.14, 0.08]
    lam_res = calculate_kyle_lambda(signed_vols, price_changes)
    assert lam_res["kyle_lambda"] > 0
    assert lam_res["r_squared"] > 0.9


def test_markout_and_adverse_selection():
    from quantum.research.microstructure.markout import calculate_trade_markouts

    # Trade: BUY 100 shares at 100.5 at t=1.0s
    # Prevailing mid at t=1.0s was 100.0
    # Future mid-prices at t=1.1s (100.2), t=2.0s (100.4), t=6.0s (100.7)
    trade_time = datetime(2024, 1, 1, 9, 15, 1, tzinfo=KOLKATA)
    future_times = [
        trade_time + timedelta(milliseconds=100),
        trade_time + timedelta(seconds=1),
        trade_time + timedelta(seconds=5),
    ]
    future_mids = [100.2, 100.4, 100.7]

    markout = calculate_trade_markouts(
        fill_price=100.5,
        trade_time=trade_time,
        aggressor_side=AggressorSide.BUY,
        future_times=future_times,
        future_mids=future_mids,
        horizons_seconds=[0.1, 1.0, 5.0],
        pre_trade_mid=100.0,
    )

    # For passive provider (selling at 100.5):
    # at +0.1s: mid is 100.2 -> passive markout = 100.5 - 100.2 = +0.3
    # at +1.0s: mid is 100.4 -> passive markout = 100.5 - 100.4 = +0.1
    # at +5.0s: mid is 100.7 -> passive markout = 100.5 - 100.7 = -0.2 (adverse selection!)
    res = markout["horizons"]
    assert res["0.1s"]["passive_markout"] == pytest.approx(0.3)
    assert res["1.0s"]["passive_markout"] == pytest.approx(0.1)
    assert res["5.0s"]["passive_markout"] == pytest.approx(-0.2)
    assert res["5.0s"]["adverse_selection"] == pytest.approx(0.7)  # 100.7 - 100.0


def test_execution_quality_spread_decomposition():
    from quantum.research.microstructure.execution_quality import (
        calculate_execution_quality,
    )

    # Effective spread = 2 * s * (P_fill - M_t)
    # Trade: BUY at 101.0, mid was 100.0 -> Effective spread = 2 * (+1) * (101.0 - 100.0) = 2.0
    # Future mid at 5s is 100.6
    # Realized spread = 2 * s * (P_fill - M_{t+5}) = 2 * (+1) * (101.0 - 100.6) = 0.8
    # Price impact = 2 * s * (M_{t+5} - M_t) = 2 * (+1) * (100.6 - 100.0) = 1.2
    # Check identity: S_eff (2.0) == S_real (0.8) + PI (1.2)
    eq = calculate_execution_quality(
        fill_price=101.0,
        pre_trade_mid=100.0,
        post_trade_mid=100.6,
        side=AggressorSide.BUY,
        quoted_bid=99.5,
        quoted_ask=100.5,
    )
    assert eq["effective_spread"] == pytest.approx(2.0)
    assert eq["realized_spread"] == pytest.approx(0.8)
    assert eq["price_impact"] == pytest.approx(1.2)
    assert eq["effective_spread"] == pytest.approx(eq["realized_spread"] + eq["price_impact"])
    assert eq["quoted_spread"] == 1.0
    assert eq["price_slippage"] == pytest.approx(0.5)  # 101.0 - 100.5
