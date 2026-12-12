"""Numerical and domain contracts for simulation-only market-making primitives."""

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st


def test_avellaneda_handles_extreme_finite_gamma_to_k_ratio():
    from quantum.strategies.market_making.quoting import quote_prices

    assert quote_prices(Decimal("100"), 0, 0.0, policy="avellaneda", gamma=1e308, k=1e-308) == (
        Decimal("99.95"),
        Decimal("100.05"),
    )
    with pytest.raises(ValueError):
        quote_prices(Decimal("100"), 0, 0.0, policy="avellaneda", gamma=0.0, k=5e-324)


def test_fair_value_mid_is_decimal_from_existing_price_levels():
    from quantum.research.microstructure.models import PriceLevel
    from quantum.strategies.market_making.fair_value import estimate_fair_value

    bids = [PriceLevel(price=100.0, size=300.0)]
    asks = [PriceLevel(price=101.0, size=100.0)]
    assert estimate_fair_value(bids, asks) == Decimal("100.5")


def test_fill_probability_matches_poisson_scenario_and_zero_exposure():
    import math

    from quantum.strategies.market_making.fill_probability import fill_probability

    assert fill_probability(0.0, 2.0, arrival_rate=0.5) == pytest.approx(-math.expm1(-1.0))
    assert fill_probability(0.0, 0.0) == 0.0
    assert fill_probability(0.0, 1.0, arrival_rate=0.0) == 0.0
    assert fill_probability(0.0, 1e-15) == pytest.approx(1e-15, rel=1e-14)


def test_queue_trade_consumes_ahead_before_partial_integer_fill():
    from quantum.strategies.market_making.queue_model import QueuePosition

    queue = QueuePosition(ahead=2.5, remaining=4)
    assert queue.trade(2.0) == 0
    assert (queue.ahead, queue.remaining) == (0.5, 4)
    assert queue.trade(2.2) == 1
    assert (queue.ahead, queue.remaining) == (0.0, 3)
    assert queue.trade(0.9) == 0
    assert queue.trade(100.0) == 3
    assert queue.remaining == 0
    assert queue.trade(100.0) == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"bids": []},
        {"asks": []},
        {"model": "unknown"},
        {"ofi": float("nan")},
        {"coefficient": float("inf")},
        {"trade_imbalance": float("nan")},
        {"trade_imbalance": 1.1},
        {"trade_imbalance": -1.1},
        {"model": "ofi", "ofi": -20000.0},
        {"bids": [(101.0, 1.0)]},
        {"bids": [(102.0, 1.0)]},
        {"bids": [(99.0, 1.0), (100.0, 1.0)]},
        {"asks": [(102.0, 1.0), (101.0, 1.0)]},
        {"bids": [(100.0, -1.0)]},
        {"bids": [(float("nan"), 1.0)]},
        {"asks": [(float("inf"), 1.0)]},
        {"asks": [(101.0, float("inf"))]},
    ],
)
def test_fair_value_rejects_invalid_features_or_books(overrides):
    from types import SimpleNamespace

    from quantum.research.microstructure.models import PriceLevel
    from quantum.strategies.market_making.fair_value import estimate_fair_value

    args = {
        "bids": [PriceLevel(price=100.0, size=1.0)],
        "asks": [PriceLevel(price=101.0, size=1.0)],
    }
    for key, value in overrides.items():
        args[key] = (
            [SimpleNamespace(price=p, size=q) for p, q in value]
            if key in ("bids", "asks")
            else value
        )
    with pytest.raises(ValueError):
        estimate_fair_value(**args)


@pytest.mark.parametrize(
    "model, expected", [("microprice", "100.75"), ("ofi", "100.52"), ("short_term", "100.78")]
)
def test_fair_value_reuses_microstructure_and_explicit_linear_scenarios(model, expected):
    from quantum.research.microstructure.models import PriceLevel
    from quantum.strategies.market_making.fair_value import estimate_fair_value

    bids = [PriceLevel(price=100.0, size=300.0)]
    asks = [PriceLevel(price=101.0, size=100.0)]
    assert estimate_fair_value(bids, asks, model=model, ofi=2.0, trade_imbalance=0.5) == Decimal(
        expected
    )


@pytest.mark.parametrize(
    "predictions, outcomes",
    [
        ([], []),
        ([0.5], []),
        ([float("nan")], [0]),
        ([float("inf")], [0]),
        ([-0.1], [0]),
        ([1.1], [1]),
        ([0.5], [2]),
        ([0.5], [float("nan")]),
        ([0.5], [0.5]),
    ],
)
def test_reliability_rejects_empty_mismatched_or_invalid_observations(predictions, outcomes):
    from quantum.strategies.market_making.fill_probability import reliability

    with pytest.raises(ValueError):
        reliability(predictions, outcomes)


def test_reliability_reports_brier_and_reliability_bins_without_calibration_claim():
    from quantum.strategies.market_making.fill_probability import reliability

    result = reliability([0.0, 0.25, 0.75, 1.0], [0, 1, 0, 1])
    assert result["count"] == 4
    assert result["brier_score"] == pytest.approx(0.28125)
    assert result["mean_prediction"] == result["observed_rate"] == 0.5
    assert result["calibration_error"] == pytest.approx(0.375)
    assert sum(b["count"] for b in result["bins"]) == 4
    assert result["evidence"] == "descriptive_only_not_calibration"


@pytest.mark.parametrize(
    "overrides",
    [
        {"distance": -1.0},
        {"distance": float("nan")},
        {"seconds": -1.0},
        {"seconds": float("inf")},
        {"arrival_rate": -1.0},
        {"arrival_rate": float("inf")},
        {"decay": -1.0},
        {"decay": float("nan")},
        {"queue_ahead": -1.0},
        {"queue_ahead": float("inf")},
        {"size": 0},
        {"size": 1.5},
        {"size": True},
        {"volatility": -1.0},
        {"volatility": float("inf")},
        {"flow": float("nan")},
        {"flow": float("inf")},
        {"flow": True},
    ],
)
def test_fill_probability_rejects_invalid_domain_even_at_zero_time(overrides):
    from quantum.strategies.market_making.fill_probability import fill_probability

    args = {"distance": 0.0, "seconds": 0.0}
    args.update(overrides)
    with pytest.raises(ValueError):
        fill_probability(**args)


def test_fill_probability_scenario_monotonicity_and_extremes():
    from quantum.strategies.market_making.fill_probability import fill_probability as p

    base = p(0.1, 1.0)
    assert p(0.2, 1.0) < base < p(0.1, 2.0)
    assert p(0.1, 1.0, queue_ahead=2.0) < base
    assert p(0.1, 1.0, size=2) < base
    assert p(0.1, 1.0, volatility=1.0) > base
    assert p(0.1, 1.0, flow=-1.0) < base < p(0.1, 1.0, flow=1.0)
    assert p(0.0, 1e308, arrival_rate=1e308, flow=1e308) == 1.0
    assert p(1e308, 1.0, decay=1e308) == 0.0


@pytest.mark.parametrize(
    "ahead, remaining",
    [(-1.0, 1), (float("nan"), 1), (float("inf"), 1), (1.0, -1), (1.0, 1.5), (1.0, True)],
)
def test_queue_rejects_invalid_initial_state(ahead, remaining):
    from quantum.strategies.market_making.queue_model import QueuePosition

    with pytest.raises(ValueError):
        QueuePosition(ahead, remaining)


@pytest.mark.parametrize(
    "method, args",
    [
        ("trade", (-1.0,)),
        ("trade", (float("nan"),)),
        ("trade", (float("inf"),)),
        ("cancel", (-1.0, 0.5)),
        ("cancel", (1.0, -0.1)),
        ("cancel", (1.0, 1.1)),
        ("cancel", (1.0, float("nan"))),
    ],
)
def test_queue_rejects_invalid_events_without_mutation(method, args):
    from quantum.strategies.market_making.queue_model import QueuePosition

    queue = QueuePosition(10.0, 5)
    with pytest.raises(ValueError):
        getattr(queue, method)(*args)
    assert (queue.ahead, queue.remaining) == (10.0, 5)


@pytest.mark.parametrize(
    "displayed, scenario",
    [
        (-1.0, "baseline"),
        (float("nan"), "optimistic"),
        (float("inf"), "baseline"),
        (1.0, "exact"),
        (1e308, "conservative"),
    ],
)
def test_queue_ahead_rejects_invalid_scenarios(displayed, scenario):
    from quantum.strategies.market_making.queue_model import queue_ahead

    with pytest.raises(ValueError):
        queue_ahead(displayed, scenario)


@pytest.mark.parametrize(
    "scenario, expected", [("optimistic", 0.0), ("baseline", 7.0), ("conservative", 14.0)]
)
def test_queue_ahead_is_an_explicit_scenario(scenario, expected):
    from quantum.strategies.market_making.queue_model import queue_ahead

    assert queue_ahead(7.0, scenario) == expected


def test_queue_cancellation_reduces_only_estimated_ahead():
    from quantum.strategies.market_making.queue_model import QueuePosition

    queue = QueuePosition(ahead=10.0, remaining=5)
    queue.cancel(6.0, 0.5)
    assert (queue.ahead, queue.remaining) == (7.0, 5)
    queue.cancel(100.0, 1.0)
    assert (queue.ahead, queue.remaining) == (0.0, 5)


@pytest.mark.parametrize(
    "overrides",
    [
        {"fair": Decimal("NaN")},
        {"fair": Decimal("Infinity")},
        {"fair": Decimal("0")},
        {"fair": Decimal("0.01")},
        {"fair": 100.0},
        {"sigma": float("nan")},
        {"sigma": float("inf")},
        {"sigma": -1.0},
        {"gamma": -1.0},
        {"gamma": float("nan")},
        {"horizon": -1.0},
        {"horizon": float("inf")},
        {"k": 0.0},
        {"k": float("nan")},
        {"tick": Decimal("0")},
        {"tick": Decimal("Infinity")},
        {"half_spread": Decimal("-1")},
        {"half_spread": Decimal("NaN")},
        {"min_spread": Decimal("0")},
        {"min_spread": Decimal("NaN")},
        {"policy": "unknown"},
        {"inventory_deviation": 1.5},
        {"inventory_deviation": True},
        {"policy": "inventory", "inventory_deviation": 100000},
    ],
)
def test_quote_rejects_invalid_domain_and_nonpositive_prices(overrides):
    from quantum.strategies.market_making.quoting import quote_prices

    arguments = {"fair": Decimal("100"), "inventory_deviation": 0, "sigma": 1.0}
    arguments.update(overrides)
    with pytest.raises(ValueError):
        quote_prices(**arguments)


@given(
    cents=st.integers(10000, 100000),
    tick_cents=st.integers(1, 50),
    spread_cents=st.integers(1, 100),
)
def test_quote_tick_and_minimum_spread_properties(cents, tick_cents, spread_cents):
    from quantum.strategies.market_making.quoting import quote_prices

    fair = Decimal(cents) / 100
    tick = Decimal(tick_cents) / 100
    minimum = Decimal(spread_cents) / 100
    bid, ask = quote_prices(fair, 0, 0.0, tick=tick, half_spread=Decimal("0"), min_spread=minimum)
    assert bid % tick == ask % tick == 0
    assert 0 < bid <= fair - minimum / 2
    assert ask >= fair + minimum / 2
    assert ask - bid >= minimum


@pytest.mark.parametrize("gamma", [0.1, 0.0, 1e-14, 5e-324])
def test_avellaneda_matches_numerical_reservation_and_stable_limit(gamma):
    import math
    from decimal import ROUND_CEILING, ROUND_FLOOR

    from quantum.strategies.market_making.quoting import quote_prices

    reservation = Decimal("100") - Decimal(str(gamma)) * 2 * Decimal("4") * 3
    liquidity = 1 / 10 if gamma == 0 or gamma / 10 == 0 else math.log1p(gamma / 10) / gamma
    width = Decimal(str(gamma)) * 4 * 3 / 2 + Decimal(str(liquidity))
    tick = Decimal("0.000001")
    expected = (
        ((reservation - width) / tick).to_integral_value(rounding=ROUND_FLOOR) * tick,
        ((reservation + width) / tick).to_integral_value(rounding=ROUND_CEILING) * tick,
    )
    assert (
        quote_prices(
            Decimal("100"), 2, 2.0, policy="avellaneda", gamma=gamma, horizon=3.0, tick=tick
        )
        == expected
    )


@pytest.mark.parametrize("policy", ["inventory", "microprice", "ofi"])
def test_inventory_policies_lower_both_quotes_when_long(policy):
    from quantum.strategies.market_making.quoting import quote_prices

    long = quote_prices(Decimal("100"), 2, 2.0, policy=policy)
    flat = quote_prices(Decimal("100"), 0, 2.0, policy=policy)
    short = quote_prices(Decimal("100"), -2, 2.0, policy=policy)
    assert long == (Decimal("99.10"), Decimal("99.30"))
    assert long[0] < flat[0] < short[0]
    assert long[1] < flat[1] < short[1]


def test_fixed_quotes_round_outward_without_inventory_skew():
    from quantum.strategies.market_making.quoting import quote_prices

    assert quote_prices(Decimal("100.03"), 20, 2.0) == (Decimal("99.90"), Decimal("100.15"))
