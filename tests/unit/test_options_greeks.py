"""Synthetic European sensitivities; theta/year and vega/rho per unit input."""

import math

import pytest


@pytest.mark.parametrize("kind", ["CALL", "PUT"])
@pytest.mark.parametrize(
    "spot,strike,time,rate,vol,dividend",
    [
        (100, 100, 1, 0.05, 0.2, 0),
        (120, 97, 2, -0.03, 0.4, -0.01),
        (80, 110, 0.2, 0.04, 0.6, 0.07),
    ],
)
def test_analytic_greeks_match_independent_price_differences(
    kind, spot, strike, time, rate, vol, dividend
):
    from quantum.research.options.greeks import analytic_greeks
    from quantum.research.options.pricing import bsm_price

    def value(s=spot, t=time, r=rate, v=vol):
        return bsm_price(s, strike, t, r, v, kind, dividend)

    ds, dt, dr, dv = spot * 1e-4, time * 1e-4, 1e-5, 1e-5
    expected = {
        "delta": (value(s=spot + ds) - value(s=spot - ds)) / (2 * ds),
        "gamma": (value(s=spot + ds) - 2 * value() + value(s=spot - ds)) / ds**2,
        "theta": (value(t=time - dt) - value(t=time + dt)) / (2 * dt),
        "vega": (value(v=vol + dv) - value(v=vol - dv)) / (2 * dv),
        "rho": (value(r=rate + dr) - value(r=rate - dr)) / (2 * dr),
    }
    result = analytic_greeks(spot, strike, time, rate, vol, kind, dividend)
    assert result == pytest.approx(expected, rel=2e-5, abs=1e-7)
    if (spot, strike, time, rate, vol, dividend, kind) == (100, 100, 1, 0.05, 0.2, 0, "CALL"):
        assert result == pytest.approx(
            {
                "delta": 0.6368306511756191,
                "gamma": 0.018762017345846895,
                "theta": -6.414027546438197,
                "vega": 37.52403469169379,
                "rho": 53.232481545376345,
            }
        )


@pytest.mark.parametrize("field", ["spot", "strike", "time", "volatility"])
@pytest.mark.parametrize("bad", [0, -1, True, math.nan, math.inf, "1"])
def test_analytic_refuses_singular_or_invalid_derivative_domain(field, bad):
    from quantum.research.options.greeks import analytic_greeks

    args = dict(spot=100, strike=100, time=1, rate=0.05, volatility=0.2)
    args[field] = bad
    with pytest.raises(ValueError, match=field):
        analytic_greeks(**args)


@pytest.mark.parametrize(
    "field,bad",
    [
        ("rate", True),
        ("rate", math.inf),
        ("dividend", math.nan),
        ("option_type", "call"),
        ("option_type", []),
        ("exercise_style", "AMERICAN"),
        ("exercise_style", True),
        ("discrete_dividends", [(0.5, 2)]),
    ],
)
def test_analytic_refuses_unsupported_or_invalid_inputs(field, bad):
    from quantum.research.options.greeks import analytic_greeks

    args = dict(spot=100, strike=100, time=1, rate=0.05, volatility=0.2)
    args[field] = bad
    with pytest.raises(ValueError, match=field):
        analytic_greeks(**args)


def test_analytic_refuses_unrepresentable_intermediates():
    from quantum.research.options.greeks import analytic_greeks

    with pytest.raises(ValueError, match="numeric domain"):
        analytic_greeks(100, 100, 2, 0.01, 0.2, dividend=-1e308)


@pytest.mark.parametrize("kind", ["CALL", "PUT"])
@pytest.mark.parametrize(
    "args",
    [
        (100, 100, 1, 0.05, 0.2),
        (120, 97, 2, -0.03, 0.4),
        (0.01, 0.01, 0.001, 0.0, 0.02),
        (100, 100, 0.001, 0.0, 0.02),
    ],
)
def test_numerical_greeks_use_independent_price_bumps(kind, args, monkeypatch):
    from quantum.research.options import greeks

    expected = greeks.analytic_greeks(*args, kind, 0.01)

    def forbidden(*args, **kwargs):
        raise AssertionError("Numerical Greeks must not call analytic_greeks")

    monkeypatch.setattr(greeks, "analytic_greeks", forbidden)
    result = greeks.numerical_greeks(*args, kind, 0.01, relative_bump=1e-5)
    assert result == pytest.approx(expected, rel=0.002, abs=2e-5)


@pytest.mark.parametrize("bad", [0, -0.1, True, math.inf, math.nan, "0.01", 1e-320])
def test_numerical_refuses_invalid_or_unresolvable_bumps(bad):
    from quantum.research.options.greeks import numerical_greeks

    with pytest.raises(ValueError, match="relative_bump|numeric domain"):
        numerical_greeks(100, 100, 1, 0.05, 0.2, relative_bump=bad)


@pytest.mark.parametrize("method", ["analytic_greeks", "numerical_greeks"])
def test_european_greek_parity_identities(method):
    from quantum.research.options import greeks

    fn = getattr(greeks, method)
    s, k, t, r, q = 120, 97, 2, -0.03, 0.04
    call = fn(s, k, t, r, 0.4, "CALL", q)
    put = fn(s, k, t, r, 0.4, "PUT", q)
    assert call["delta"] - put["delta"] == pytest.approx(math.exp(-q * t), rel=1e-6)
    assert call["gamma"] == pytest.approx(put["gamma"], rel=1e-5)
    assert call["vega"] == pytest.approx(put["vega"], rel=1e-6)
    assert call["rho"] - put["rho"] == pytest.approx(k * t * math.exp(-r * t), rel=1e-6)
    assert call["theta"] - put["theta"] == pytest.approx(
        q * s * math.exp(-q * t) - r * k * math.exp(-r * t), rel=1e-6
    )


@pytest.mark.parametrize(
    "field,bad",
    [
        ("spot", 0),
        ("strike", 0),
        ("time", 0),
        ("volatility", 0),
        ("spot", True),
        ("rate", math.inf),
        ("dividend", math.nan),
        ("exercise_style", "AMERICAN"),
        ("option_type", "bad"),
        ("discrete_dividends", []),
    ],
)
def test_numerical_refuses_singular_or_unsupported_inputs(field, bad):
    from quantum.research.options.greeks import numerical_greeks

    args = dict(spot=100, strike=100, time=1, rate=0.05, volatility=0.2)
    args[field] = bad
    with pytest.raises(ValueError, match=field):
        numerical_greeks(**args)


def test_numerical_large_relative_bump_stays_inside_positive_domain(monkeypatch):
    from quantum.research.options import pricing
    from quantum.research.options.greeks import numerical_greeks

    original = pricing.bsm_price
    seen = []

    def record(spot, strike, time, rate, volatility, option_type="CALL", dividend=0):
        seen.append((spot, strike, time, rate, volatility))
        return original(spot, strike, time, rate, volatility, option_type, dividend)

    monkeypatch.setattr(pricing, "bsm_price", record)
    result = numerical_greeks(0.01, 0.01, 1e-6, 0, 0.02, relative_bump=2)
    assert all(math.isfinite(value) for value in result.values())
    assert len(seen) == 9
    assert all(s > 0 and k > 0 and t > 0 and v > 0 for s, k, t, _, v in seen)
    assert min(t for _, _, t, _, _ in seen) == pytest.approx(0.5e-6)


def test_aggregate_quantities_multipliers_and_underlying_delta():
    from quantum.research.options.greeks import aggregate_greeks, analytic_greeks

    call = analytic_greeks(100, 100, 1, 0.05, 0.2)
    put = analytic_greeks(100, 100, 1, 0.05, 0.2, "PUT")
    before = call.copy(), put.copy()
    result = aggregate_greeks([(call, 2, 50.0), (put, -3, 25.0)], underlying_quantity=17.5)
    assert result == pytest.approx(
        {key: 100 * call[key] - 75 * put[key] + (17.5 if key == "delta" else 0) for key in call}
    )
    assert (call, put) == before
    assert aggregate_greeks([], underlying_quantity=-4) == {
        "delta": -4,
        "gamma": 0,
        "theta": 0,
        "vega": 0,
        "rho": 0,
    }


@pytest.mark.parametrize(
    "field,bad",
    [
        ("quantity", True),
        ("quantity", 1.5),
        ("quantity", math.inf),
        ("multiplier", True),
        ("multiplier", 0),
        ("multiplier", -1),
        ("multiplier", math.nan),
        ("multiplier", math.inf),
        ("delta", True),
        ("gamma", math.nan),
        ("rho", math.inf),
        ("underlying_quantity", True),
        ("underlying_quantity", math.inf),
    ],
)
def test_aggregate_validates_all_sensitivities_and_units(field, bad):
    from quantum.research.options.greeks import aggregate_greeks

    row = dict.fromkeys(("delta", "gamma", "theta", "vega", "rho"), 1.0)
    quantity, multiplier, underlying = 1, 50.0, 0.0
    if field == "quantity":
        quantity = bad
    elif field == "multiplier":
        multiplier = bad
    elif field == "underlying_quantity":
        underlying = bad
    else:
        row[field] = bad
    with pytest.raises(ValueError, match=field):
        aggregate_greeks([(row, quantity, multiplier)], underlying)


@pytest.mark.parametrize("positions", [None, {}, [({}, 1, 50)], [(None, 1, 50)], [(1, 2)]])
def test_aggregate_rejects_malformed_positions(positions):
    from quantum.research.options.greeks import aggregate_greeks

    with pytest.raises(ValueError, match="positions|Greek"):
        aggregate_greeks(positions)


def test_aggregate_refuses_overflow():
    from quantum.research.options.greeks import aggregate_greeks

    row = dict.fromkeys(("delta", "gamma", "theta", "vega", "rho"), 1e308)
    with pytest.raises(ValueError, match="numeric domain"):
        aggregate_greeks([(row, 2, 2)])
