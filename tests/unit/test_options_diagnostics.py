"""Synthetic European parity and shape diagnostics, never trade recommendations."""

import math

import pytest


@pytest.mark.parametrize("time", [0, 0.5, 2])
def test_parity_reports_observed_theoretical_and_residual_with_shared_bounds(time):
    from quantum.research.options.diagnostics import parity_residual
    from quantum.research.options.pricing import bsm_price, price_bounds

    args = (120, 97, time, -0.03)
    call = bsm_price(*args, 0.4, "CALL", 0.04)
    put = bsm_price(*args, 0.4, "PUT", 0.04)
    result = parity_residual(call, put, *args, dividend=0.04)
    assert result["theoretical"] == pytest.approx(
        120 * math.exp(-0.04 * time) - 97 * math.exp(0.03 * time)
    )
    assert result["observed"] == pytest.approx(call - put)
    assert result["residual"] == pytest.approx(0, abs=1e-12)
    assert result["call_bounds"] == price_bounds(*args, "CALL", 0.04)
    assert result["put_bounds"] == price_bounds(*args, "PUT", 0.04)
    shifted = parity_residual(call + 1, put, *args, dividend=0.04)
    assert shifted["residual"] == pytest.approx(1)
    assert "alert" not in result and "trade" not in result


@pytest.mark.parametrize(
    "field,bad",
    [
        ("call", True),
        ("call", -1),
        ("call", math.inf),
        ("put", math.nan),
        ("put", "1"),
        ("spot", True),
        ("strike", -1),
        ("time", -1),
        ("rate", math.inf),
        ("dividend", math.nan),
        ("exercise_style", "AMERICAN"),
        ("discrete_dividends", []),
    ],
)
def test_parity_refuses_invalid_inputs_and_unsupported_assumptions(field, bad):
    from quantum.research.options.diagnostics import parity_residual

    args = dict(call=10, put=5, spot=100, strike=100, time=1, rate=0.05)
    args[field] = bad
    with pytest.raises(ValueError, match=field):
        parity_residual(**args)


@pytest.mark.parametrize(
    "quotes,interval,contains_zero",
    [
        ((9, 11, 4, 6), (-2, 2), True),
        ((13, 14, 4, 5), (3, 5), False),
        ((6, 7, 5, 6), (-5, -3), False),
        ((10, 10, 5, 5), (0, 0), True),
    ],
)
def test_quote_parity_is_a_bidask_residual_interval_not_a_mid_signal(
    quotes, interval, contains_zero
):
    from quantum.research.options.diagnostics import quote_parity_interval

    result = quote_parity_interval(*quotes, 105, 100, 1, 0)
    assert result["theoretical"] == 5
    assert result["residual_interval"] == pytest.approx(interval)
    assert result["contains_zero"] is contains_zero
    assert result["warnings"]
    assert any("not executable" in warning for warning in result["warnings"])
    assert "trade" not in result and "alert" not in result


@pytest.mark.parametrize(
    "field,bad",
    [
        ("call_bid", True),
        ("call_bid", -1),
        ("call_ask", math.inf),
        ("put_bid", math.nan),
        ("put_ask", "6"),
        ("call_bid", 12),
        ("put_bid", 7),
    ],
)
def test_quote_parity_refuses_malformed_or_crossed_markets(field, bad):
    from quantum.research.options.diagnostics import quote_parity_interval

    args = dict(call_bid=9, call_ask=11, put_bid=4, put_ask=6, spot=105, strike=100, time=1, rate=0)
    args[field] = bad
    with pytest.raises(ValueError, match="call_|put_|crossed"):
        quote_parity_interval(**args)


def test_quote_parity_warns_on_bounds_without_clipping_quotes():
    from quantum.research.options.diagnostics import quote_parity_interval

    result = quote_parity_interval(110, 111, 4, 6, 105, 100, 1, 0)
    assert result["residual_interval"] == (99, 102)
    assert any("call" in warning and "bounds" in warning for warning in result["warnings"])


@pytest.mark.parametrize(
    "s,t,r,q", [(100, 2, 0.05, 0.02), (120, 0, -0.03, 0.04), (80, 1, -0.1, -0.02)]
)
def test_forward_price_uses_continuous_carry(s, t, r, q):
    from quantum.research.options.diagnostics import forward_price

    assert forward_price(s, t, r, q) == pytest.approx(s * math.exp((r - q) * t))


@pytest.mark.parametrize(
    "field,bad",
    [
        ("spot", -1),
        ("spot", True),
        ("time", -1),
        ("time", math.nan),
        ("rate", math.inf),
        ("dividend", True),
        ("discrete_dividends", [(0.5, 1)]),
    ],
)
def test_forward_price_validates_domain_and_cash_dividend_refusal(field, bad):
    from quantum.research.options.diagnostics import forward_price

    args = dict(spot=100, time=1, rate=0.05)
    args[field] = bad
    with pytest.raises(ValueError, match=field):
        forward_price(**args)


def test_forward_price_fails_closed_on_unrepresentable_domain():
    from quantum.research.options.diagnostics import forward_price

    with pytest.raises(ValueError, match="numeric domain"):
        forward_price(100, 2, 1e308)


@pytest.mark.parametrize(
    "strikes,prices,slopes,monotonic,convex",
    [
        ([80, 90, 120], [25, 18, 6], [-0.7, -0.4], True, True),
        ([80, 90, 120], [25, 20, 3], [-0.5, -17 / 30], True, False),
        ([80, 90, 120], [20, 21, 3], [0.1, -0.6], False, False),
        ([80, 90, 120], [20, 10, 10], [-1, 0], True, True),
    ],
)
def test_strike_diagnostics_use_unequal_grid_slopes(strikes, prices, slopes, monotonic, convex):
    from quantum.research.options.diagnostics import strike_diagnostics

    result = strike_diagnostics(strikes, prices)
    assert result["slopes"] == pytest.approx(slopes)
    assert result["is_monotonic"] is monotonic
    assert result["is_convex"] is convex
    assert result["monotonic_violations"] == [i for i, slope in enumerate(slopes) if slope > 0]
    assert result["convexity_violations"] == [
        i + 1 for i in range(len(slopes) - 1) if slopes[i + 1] < slopes[i]
    ]
    assert "trade" not in result and "alert" not in result


@pytest.mark.parametrize(
    "strikes,prices",
    [
        ([], []),
        ([100], [10]),
        ([90, 100, 110], [10, 5]),
        ([90, 90, 110], [10, 5, 1]),
        ([100, 90, 110], [10, 5, 1]),
        ([0, 100, 110], [10, 5, 1]),
        ([True, 100, 110], [10, 5, 1]),
        ([90, 100, math.inf], [10, 5, 1]),
        ([90, 100, 110], [10, -1, 1]),
        ([90, 100, 110], [True, 5, 1]),
        ([90, 100, 110], [10, math.nan, 1]),
    ],
)
def test_strike_diagnostics_refuses_bad_grids_without_sorting_or_repair(strikes, prices):
    from quantum.research.options.diagnostics import strike_diagnostics

    with pytest.raises(ValueError, match="strikes|call_prices|grid"):
        strike_diagnostics(strikes, prices)


def test_strike_diagnostics_refuses_nonfinite_slopes():
    from quantum.research.options.diagnostics import strike_diagnostics

    with pytest.raises(ValueError, match="numeric domain"):
        strike_diagnostics([1e-308, 2e-308, 3e-308], [1e308, 0, 0])
