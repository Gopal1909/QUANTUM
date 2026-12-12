"""Independent backward-induction checks for the CRR research pricer."""

import importlib
import importlib.util
import math

import pytest

from quantum.research.options.pricing import bsm_price


def tree_price(*args, **kwargs):
    name = "quantum.research.options.binomial"
    assert importlib.util.find_spec(name) is not None, "CRR pricer is not implemented"
    return importlib.import_module(name).binomial_price(*args, **kwargs)


def reference_tree(spot, strike, time, rate, sigma, kind, dividend, steps, american=False):
    """Small-tree reference using literal node powers, independent of production."""
    dt = time / steps
    up = math.exp(sigma * math.sqrt(dt))
    down = 1 / up
    probability = (math.exp((rate - dividend) * dt) - down) / (up - down)
    sign = 1 if kind == "CALL" else -1
    values = [
        max(sign * (spot * up**j * down ** (steps - j) - strike), 0) for j in range(steps + 1)
    ]
    for level in range(steps - 1, -1, -1):
        values = [
            math.exp(-rate * dt) * ((1 - probability) * values[j] + probability * values[j + 1])
            for j in range(level + 1)
        ]
        if american:
            values = [
                max(value, sign * (spot * up**j * down ** (level - j) - strike))
                for j, value in enumerate(values)
            ]
    return values[0]


@pytest.mark.parametrize("steps", [1, 2])
@pytest.mark.parametrize("kind", ["CALL", "PUT"])
def test_small_european_tree_matches_independent_backward_reference(steps, kind):
    args = (93, 100, 0.8, 0.04, 0.32, kind, 0.02)
    assert tree_price(*args, steps=steps) == pytest.approx(
        reference_tree(*args, steps), rel=1e-13, abs=1e-13
    )


@pytest.mark.parametrize("steps", [1, 2, 12])
@pytest.mark.parametrize("kind,rate,dividend", [("PUT", 0.15, 0.01), ("CALL", 0.01, 0.3)])
def test_american_exercise_matches_independent_tree(steps, kind, rate, dividend):
    args = (100, 105, 1, rate, 0.4, kind, dividend)
    assert tree_price(*args, steps=steps, exercise_style="AMERICAN") == pytest.approx(
        reference_tree(*args, steps, american=True), rel=1e-12
    )


@pytest.mark.parametrize("kind", ["CALL", "PUT"])
def test_european_tree_converges_to_bsm(kind):
    args = (100, 103, 1.3, -0.01, 0.3, kind, 0.04)
    expected = bsm_price(*args)
    assert abs(tree_price(*args, steps=1000) - expected) < 0.005


def test_american_put_dominates_european_and_nondividend_call_has_no_premium():
    args = (100, 110, 1, 0.08, 0.25)
    assert tree_price(*args, "PUT", exercise_style="AMERICAN") > tree_price(*args, "PUT")
    assert tree_price(*args, exercise_style="AMERICAN") == pytest.approx(tree_price(*args))


@pytest.mark.parametrize("kind", ["CALL", "PUT"])
@pytest.mark.parametrize("rate,dividend", [(0.15, 0.4), (-0.2, -0.4), (-0.3, 0.1)])
@pytest.mark.parametrize("style", ["EUROPEAN", "AMERICAN"])
def test_zero_volatility_optimizes_discounted_payoff_over_tree_dates(kind, rate, dividend, style):
    spot, strike, time, steps = 100, 105, 2, 19
    sign = 1 if kind == "CALL" else -1
    dates = range(steps + 1) if style == "AMERICAN" else [steps]
    expected = max(
        math.exp(-rate * i * time / steps)
        * max(sign * (spot * math.exp((rate - dividend) * i * time / steps) - strike), 0)
        for i in dates
    )
    assert tree_price(
        spot, strike, time, rate, 0, kind, dividend, steps=steps, exercise_style=style
    ) == pytest.approx(expected, rel=1e-13)


@pytest.mark.parametrize("style", ["EUROPEAN", "AMERICAN"])
@pytest.mark.parametrize("spot,strike", [(0, 100), (100, 0), (110, 100)])
def test_expiry_and_zero_notional_boundaries(spot, strike, style):
    assert tree_price(spot, strike, 0, -0.1, 0.2, exercise_style=style) == max(spot - strike, 0)
    if spot == 0 or strike == 0:
        expected = max(spot * math.exp(0.05), 0) if strike == 0 else 0
        assert tree_price(
            spot, strike, 1, 0.1, 0.2, dividend=-0.05, exercise_style=style
        ) == pytest.approx(expected)


@pytest.mark.parametrize(
    "field,value",
    [
        ("spot", -1),
        ("strike", -1),
        ("time", -1),
        ("volatility", -0.1),
        ("spot", True),
        ("rate", True),
        ("dividend", False),
        ("volatility", True),
        ("time", float("nan")),
        ("rate", float("inf")),
        ("spot", "100"),
        ("option_type", "call"),
        ("option_type", []),
        ("exercise_style", "BERMUDAN"),
        ("exercise_style", []),
        ("steps", True),
        ("steps", 1.5),
        ("steps", 0),
        ("steps", -1),
        ("steps", 4097),
        ("cash_dividends", [(0.5, 2)]),
        ("cash_dividends", None),
    ],
)
def test_invalid_domains_are_explicitly_refused(field, value):
    args = dict(spot=100, strike=100, time=1, rate=0.03, volatility=0.2)
    args[field] = value
    with pytest.raises(ValueError):
        tree_price(**args)


@pytest.mark.parametrize("rate,dividend", [(1, 0), (-1, 0), (0, 1)])
def test_invalid_probability_is_refused_not_clamped(rate, dividend):
    with pytest.raises(ValueError, match="probability|steps"):
        tree_price(100, 100, 1, rate, 0.01, dividend=dividend, steps=2)


@pytest.mark.parametrize(
    "args",
    [
        (100, 100, 1, 0, 1000),
        (1e308, 1, 1, 0.03, 0.3),
        (100, 100, 100, -10, 10),
    ],
)
def test_unrepresentable_tree_domains_are_refused_with_value_error(args):
    with pytest.raises(ValueError, match="numeric domain|overflow"):
        tree_price(*args)


def test_tiny_positive_width_has_stable_probability():
    value = tree_price(100, 100, 1, 0, 1e-17, steps=2)
    assert value == pytest.approx(100 * math.sqrt(0.5) * 1e-17 / 2, rel=1e-12)
