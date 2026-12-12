"""European theoretical values only; all scenarios are synthetic numerical tests."""

import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st


def test_put_value_and_dividend_adjusted_parity():
    from quantum.research.options.pricing import bsm_price

    assert bsm_price(100, 100, 1, 0.05, 0.2, "PUT") == pytest.approx(5.573526022256971, abs=1e-12)
    call = bsm_price(120, 97, 2, -0.03, 0.4, "CALL", -0.01)
    put = bsm_price(120, 97, 2, -0.03, 0.4, "PUT", -0.01)
    assert call - put == pytest.approx(120 * math.exp(0.02) - 97 * math.exp(0.06))


def test_intrinsic_and_expiry():
    from quantum.research.options.pricing import bsm_price, intrinsic

    for spot, strike, kind, expected in [
        (120, 100, "CALL", 20),
        (80, 100, "PUT", 20),
        (80, 100, "CALL", 0),
        (120, 100, "PUT", 0),
        (0, 100, "PUT", 100),
        (100, 0, "CALL", 100),
        (0, 0, "CALL", 0),
    ]:
        assert intrinsic(spot, strike, kind) == expected
        assert bsm_price(spot, strike, 0, -0.1, 0.3, kind, 0.2) == expected


def test_zero_volatility_and_absorbing_zero_inputs():
    from quantum.research.options.pricing import bsm_price

    for spot, strike in [(100, 100), (120, 80), (0, 100), (100, 0), (0, 0)]:
        for kind, sign in [("CALL", 1), ("PUT", -1)]:
            expected = max(sign * (spot * math.exp(-0.08) - strike * math.exp(0.06)), 0)
            assert bsm_price(spot, strike, 2, -0.03, 0, kind, 0.04) == pytest.approx(expected)
            if spot == 0 or strike == 0:
                assert bsm_price(spot, strike, 2, -0.03, 0.7, kind, 0.04) == pytest.approx(expected)


@pytest.mark.parametrize("field", ["spot", "strike", "time", "rate", "volatility", "dividend"])
@pytest.mark.parametrize(
    "bad", [True, False, "1", None, 1j, math.nan, math.inf, -math.inf, 10**400]
)
def test_bsm_rejects_invalid_numeric_inputs_even_at_expiry(field, bad):
    from quantum.research.options.pricing import bsm_price

    args = dict(spot=100, strike=100, time=0, rate=0.05, volatility=0.2, dividend=0)
    args[field] = bad
    with pytest.raises(ValueError, match=field):
        bsm_price(**args)


@pytest.mark.parametrize("field", ["spot", "strike", "time", "volatility"])
def test_bsm_rejects_negative_domain_inputs(field):
    from quantum.research.options.pricing import bsm_price

    args = dict(spot=100, strike=100, time=1, rate=0.05, volatility=0.2)
    args[field] = -1
    with pytest.raises(ValueError, match=field):
        bsm_price(**args)


@pytest.mark.parametrize("bad", ["call", "put", "C", "", None, True, 1, []])
def test_option_type_is_explicit_and_not_silently_treated_as_put(bad):
    from quantum.research.options.pricing import bsm_price, intrinsic

    with pytest.raises(ValueError, match="option_type"):
        bsm_price(100, 100, 0, 0.05, 0.2, bad)
    with pytest.raises(ValueError, match="option_type"):
        intrinsic(100, 100, bad)


@pytest.mark.parametrize("field", ["spot", "strike"])
@pytest.mark.parametrize("bad", [-1, True, "100", math.nan, math.inf])
def test_intrinsic_validates_inputs(field, bad):
    from quantum.research.options.pricing import intrinsic

    args = dict(spot=100, strike=100)
    args[field] = bad
    with pytest.raises(ValueError, match=field):
        intrinsic(**args)


@pytest.mark.parametrize("kind", ["CALL", "PUT"])
def test_european_carry_bounds_and_expiry_bounds(kind):
    from quantum.research.options.pricing import bsm_price, intrinsic, price_bounds

    a, b = 120 * math.exp(-0.14), 100 * math.exp(0.06)
    expected = (max(a - b, 0), a) if kind == "CALL" else (max(b - a, 0), b)
    assert price_bounds(120, 100, 2, -0.03, kind, 0.07) == pytest.approx(expected)
    lo, hi = price_bounds(120, 100, 2, -0.03, kind, 0.07)
    assert lo <= bsm_price(120, 100, 2, -0.03, 0.3, kind, 0.07) <= hi
    payoff = intrinsic(120, 100, kind)
    assert price_bounds(120, 100, 0, -0.03, kind, 0.07) == (payoff, payoff)


@pytest.mark.parametrize(
    "field,bad",
    [
        ("spot", True),
        ("strike", -1),
        ("time", -1),
        ("rate", math.inf),
        ("dividend", math.nan),
        ("option_type", "bad"),
    ],
)
def test_bounds_validate_their_own_public_inputs(field, bad):
    from quantum.research.options.pricing import price_bounds

    args = dict(spot=100, strike=100, time=1, rate=0.05, option_type="CALL", dividend=0)
    args[field] = bad
    with pytest.raises(ValueError, match=field):
        price_bounds(**args)


@pytest.mark.parametrize(
    "kind,spot,strike,rate,dividend",
    [
        ("CALL", 150, 100, 0.01, 0.3),
        ("PUT", 50, 100, 0.3, 0.01),
    ],
)
def test_breakdown_preserves_negative_time_value_from_european_carry(
    kind, spot, strike, rate, dividend
):
    from quantum.research.options.pricing import bsm_price, intrinsic, price_breakdown

    result = price_breakdown(spot, strike, 1, rate, 0.01, kind, dividend)
    assert set(result) == {"theoretical_price", "intrinsic_value", "time_value"}
    assert result["theoretical_price"] == bsm_price(spot, strike, 1, rate, 0.01, kind, dividend)
    assert result["intrinsic_value"] == intrinsic(spot, strike, kind)
    assert result["time_value"] == result["theoretical_price"] - result["intrinsic_value"]
    assert result["time_value"] < 0
    assert price_breakdown(spot, strike, 0, rate, 0.01, kind, dividend)["time_value"] == 0
    with pytest.raises(ValueError, match="volatility"):
        price_breakdown(spot, strike, 1, rate, True, kind, dividend)


def _otm_normal_payoff(spot, strike, time, rate, volatility, kind, dividend):
    """Independent payoff integral, not a difference of normal CDFs.

    Factor the density at the exercise threshold to keep deep-tail reference
    values representable even when the probability itself underflows.
    """
    from decimal import Decimal, localcontext

    from scipy.integrate import quad

    width = volatility * math.sqrt(time)
    with localcontext() as context:
        context.prec = 60
        m = float(
            (Decimal(spot) / Decimal(strike)).ln()
            + (Decimal(rate) - Decimal(dividend)) * Decimal(time)
        )
    boundary = (-m + width * width / 2) / width
    direction = 1 if kind == "CALL" else -1
    tail = direction * boundary
    # The exercise boundary may lie just below zero for very small carry.
    assert tail >= -1

    def integrand(u):
        payoff = math.expm1(width * u) if kind == "CALL" else -math.expm1(-width * u)
        return payoff * math.exp(-tail * u - u * u / 2)

    integral, error = quad(integrand, 0, 30, epsabs=1e-25, epsrel=1e-11)
    assert error <= max(1e-25, integral * 1e-9)
    return math.exp(
        math.log(strike)
        - rate * time
        - boundary * boundary / 2
        - math.log(2 * math.pi) / 2
        + math.log(integral)
    )


@pytest.mark.parametrize(
    "spot,strike,time,rate,volatility,kind,dividend",
    [
        (100, 110, 1, 0.03, 0.2, "CALL", 0.02),
        (100, 80, 1, -0.02, 0.3, "PUT", 0.01),
        (100, 200, 1, 0, 0.05, "CALL", 0),
        (100, 50, 1, 0, 0.05, "PUT", 0),
        (100, 100.01, 1e-6, 0.01, 0.2, "CALL", 0.02),
        (100, 99.99, 1e-6, -0.01, 0.2, "PUT", -0.02),
        (100, 100, 1e-20, 0.03, 0.2, "CALL", 0.04),
        (100, 100, 1e-20, 0.04, 0.2, "PUT", 0.03),
        (1e200, 1e200 * math.exp(0.00038), 1, 0, 1e-5, "CALL", 0),
        (1e200, 1e200 * math.exp(-0.00038), 1, 0, 1e-5, "PUT", 0),
        (1e300, 1e301, 1, 0, 0.06, "CALL", 0),
        (1e301, 1e300, 1, 0, 0.06, "PUT", 0),
    ],
)
def test_otm_prices_match_independent_normal_payoff_quadrature(
    spot, strike, time, rate, volatility, kind, dividend
):
    from quantum.research.options.pricing import bsm_price

    expected = _otm_normal_payoff(spot, strike, time, rate, volatility, kind, dividend)
    assert expected > 0
    actual = bsm_price(spot, strike, time, rate, volatility, kind, dividend)
    assert actual == pytest.approx(expected, rel=2e-8, abs=0)


@pytest.mark.parametrize(
    "spot,strike,time,rate,volatility,dividend",
    [
        (100, 100, 1, -1000, 0.2, 0),
        (100, 100, 1, 0, 0.2, -1000),
        (100, 100, 1e308, 1e308, 0.2, 0),
        (100, 100, 1e308, 0, 1e308, 0),
        (1e308, 1e308, 2, 0, 0.2, -1),
    ],
)
def test_overflow_domains_raise_clear_value_error(spot, strike, time, rate, volatility, dividend):
    from quantum.research.options.pricing import bsm_price, price_bounds, price_breakdown

    with pytest.raises(ValueError, match="numeric domain|overflow"):
        bsm_price(spot, strike, time, rate, volatility, dividend=dividend)
    with pytest.raises(ValueError, match="numeric domain|overflow"):
        price_breakdown(spot, strike, time, rate, volatility, dividend=dividend)
    if volatility != 1e308:
        with pytest.raises(ValueError, match="numeric domain|overflow"):
            price_bounds(spot, strike, time, rate, dividend=dividend)


@pytest.mark.parametrize("kind", ["CALL", "PUT"])
def test_extreme_spot_strike_ratios_have_finite_parity_prices(kind):
    from quantum.research.options.pricing import bsm_price

    for spot, strike in [(1e-300, 1e300), (1e300, 1e-300)]:
        expected = max((1 if kind == "CALL" else -1) * (spot - strike), 0)
        assert bsm_price(spot, strike, 1, 0, 0.2, kind) == expected


@pytest.mark.parametrize("kind", ["CALL", "PUT"])
def test_tiny_atm_variance_retains_representable_price(kind):
    from quantum.research.options.pricing import bsm_price

    # E[positive centered normal] = 1/sqrt(2*pi); small-width limit.
    assert bsm_price(1e300, 1e300, 1, 0, 1e-200, kind) == pytest.approx(
        1e100 / math.sqrt(2 * math.pi), rel=1e-12
    )


@settings(max_examples=150, derandomize=True, deadline=None)
@given(
    spot=st.floats(1, 1000),
    strike=st.floats(1, 1000),
    time=st.floats(1e-4, 10),
    rate=st.floats(-0.2, 0.2),
    dividend=st.floats(-0.2, 0.2),
    volatility=st.floats(0.05, 2),
    scale=st.floats(0.001, 1000),
    kind=st.sampled_from(["CALL", "PUT"]),
)
def test_bounds_monotonicity_homogeneity_and_parity_properties(
    spot, strike, time, rate, dividend, volatility, scale, kind
):
    from quantum.research.options.pricing import bsm_price, price_bounds

    def price(s=spot, k=strike, v=volatility, option=kind):
        return bsm_price(s, k, time, rate, v, option, dividend)

    value = price()
    lo, hi = price_bounds(spot, strike, time, rate, kind, dividend)
    tolerance = 2e-11 * hi
    assert lo - tolerance <= value <= hi + tolerance
    assert math.isfinite(value) and value >= 0
    assert price(v=volatility * 1.1) >= value - tolerance
    assert price(s=spot * scale, k=strike * scale) == pytest.approx(
        value * scale, rel=2e-8, abs=1e-11 * hi * scale
    )
    sign = 1 if kind == "CALL" else -1
    assert sign * (price(s=spot * 1.1) - value) >= -tolerance
    assert sign * (price(k=strike * 1.1) - value) <= tolerance
    assert price(option="CALL") - price(option="PUT") == pytest.approx(
        spot * math.exp(-dividend * time) - strike * math.exp(-rate * time), abs=tolerance
    )


def test_deterministic_near_atm_common_carry_does_not_erase_moneyness():
    from quantum.research.options.pricing import bsm_price, price_bounds

    strike = 100.0
    spot = math.nextafter(strike, math.inf)
    expected = (spot - strike) * math.exp(-0.1)
    assert bsm_price(spot, strike, 1, 0.1, 0, dividend=0.1) == pytest.approx(
        expected, rel=1e-13, abs=0
    )
    assert price_bounds(spot, strike, 1, 0.1, dividend=0.1)[0] == pytest.approx(
        expected, rel=1e-13, abs=0
    )


def test_numerical_resolution_failures_raise_instead_of_nan():
    from quantum.research.options.pricing import bsm_price

    with pytest.raises(ValueError, match="numeric domain"):
        bsm_price(100, 101, 1, 0, 1e-320)
    with pytest.raises(ValueError, match="numeric domain"):
        bsm_price(100, 100, 1e-300, 0, 1e-300)


def test_published_atm_call_value():
    from quantum.research.options.pricing import bsm_price

    assert bsm_price(100.0, 100.0, 1.0, 0.05, 0.2) == pytest.approx(10.450583572185565, abs=1e-12)
