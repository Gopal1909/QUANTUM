"""Synthetic surface fixtures; not evidence of executable prices or trading edge."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from quantum.data.models import Provenance
from quantum.research.options.models import OptionContract, OptionObservation
from quantum.research.options.pricing import bsm_price

AS_OF = datetime(2024, 1, 2, tzinfo=UTC)
PROV = Provenance(source="synthetic-surface", license="test", retrieved_at=AS_OF, synthetic=True)


def quote(strike=100, days=365, sigma=0.2, *, rate=0.0, dividend=0.0):
    premium = Decimal(str(bsm_price(100, strike, days / 365, rate, sigma, dividend=dividend)))
    contract = OptionContract(
        contract_id=f"NSE:C{days}_{strike}",
        underlying="NSE:SYNTH",
        option_type="CALL",
        strike=str(strike),
        expiry=AS_OF + timedelta(days=days),
        exercise_style="EUROPEAN",
        settlement="CASH",
        multiplier="50",
        lot_size=1,
        tick_size="0.00000000000000000001",
        currency="INR",
    )
    return OptionObservation(
        contract=contract,
        spot="100",
        bid=premium,
        ask=premium,
        implied_volatility=0.9,
        exchange_timestamp=AS_OF,
        receive_timestamp=AS_OF,
        provenance=PROV,
    )


def build(observations, **kwargs):
    from quantum.research.options.surface import build_surface

    return build_surface(
        observations,
        AS_OF,
        rate=kwargs.pop("rate", 0.0),
        max_age_seconds=kwargs.pop("max_age_seconds", 10),
        **kwargs,
    )


def test_total_variance_grid_interpolates_in_forward_moneyness_then_time():
    import math

    observations = tuple(
        quote(k, days, vol, rate=0.05, dividend=0.02)
        for days, vols in [(365, (0.2, 0.3, 0.4)), (730, (0.25, 0.35, 0.45))]
        for k, vol in zip((80, 100, 130), vols, strict=True)
    )
    surface = build(observations, rate=0.05, dividend=0.02)
    time = 1.4
    k = -0.04
    strike = 100 * math.exp(0.03 * time + k)
    # Independent endpoint weights: log(K/F(T)); same k at both expiries.
    w = []
    for t, vols in [(1, (0.2, 0.3, 0.4)), (2, (0.25, 0.35, 0.45))]:
        xs = [math.log(s / 100) - 0.03 * t for s in (80, 100, 130)]
        i = 0 if k <= xs[1] else 1
        alpha = (k - xs[i]) / (xs[i + 1] - xs[i])
        w.append(t * ((1 - alpha) * vols[i] ** 2 + alpha * vols[i + 1] ** 2))
    expected = math.sqrt(((1 - 0.4) * w[0] + 0.4 * w[1]) / time)
    assert surface.volatility(strike, time) == pytest.approx(expected, abs=1e-9)
    for o, point in zip(observations, surface.points, strict=True):
        assert surface.volatility(float(o.contract.strike), point.time) == point.volatility
    for strike, time in [(79, 1), (131, 2), (100, 0.9), (100, 2.1), (80, 1.5)]:
        with pytest.raises(ValueError, match="support"):
            surface.volatility(strike, time)


@pytest.mark.parametrize(
    "change",
    [
        {"spot": Decimal("101")},
        {"exchange_timestamp": AS_OF - timedelta(seconds=1)},
        {"receive_timestamp": AS_OF + timedelta(seconds=1)},
        {"contract": "underlying"},
        {"contract": "currency"},
        {"contract": "multiplier"},
        {"contract": "exercise_style"},
        {"contract": "settlement"},
        {"implied_volatility": True},
        {"bid": Decimal("-1")},
    ],
)
def test_revalidates_full_snapshot_before_iv_filtering(change):
    other = quote(110)
    if change.get("contract"):
        key = change["contract"]
        values = dict(
            underlying="NSE:OTHER",
            currency="USD",
            multiplier=Decimal("1"),
            exercise_style="AMERICAN",
            settlement="PHYSICAL",
        )
        change = {"contract": other.contract.model_copy(update={key: values[key]})}
    other = other.model_copy(update=change)
    with pytest.raises(ValueError):
        build((quote(), other))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"rate": True},
        {"rate": float("nan")},
        {"dividend": False},
        {"dividend": float("inf")},
        {"max_age_seconds": True},
        {"max_age_seconds": -1},
        {"max_age_seconds": float("nan")},
    ],
)
def test_build_rejects_invalid_numeric_controls(kwargs):
    with pytest.raises(ValueError):
        build((quote(),), **kwargs)


def test_pit_expiry_duplicates_empty_and_query_validation():
    from quantum.research.options.surface import build_surface

    for instant, age in [
        (AS_OF.replace(tzinfo=None), 10),
        (AS_OF - timedelta(seconds=1), 10),
        (AS_OF + timedelta(seconds=11), 10),
        (AS_OF + timedelta(days=365), 1e9),
    ]:
        with pytest.raises(ValueError):
            build_surface((quote(),), instant, rate=0, max_age_seconds=age)
    for observations in [
        (),
        (quote(), quote()),
        (
            quote(),
            quote().model_copy(
                update={
                    "contract": quote().contract.model_copy(update={"contract_id": "NSE:ALIAS"})
                }
            ),
        ),
    ]:
        with pytest.raises(ValueError):
            build(observations)
    surface = build((quote(90), quote(100), quote(110)))
    for strike, time in [
        (True, 1),
        (100, True),
        (float("nan"), 1),
        (100, float("nan")),
        (0, 1),
        (100, 0),
        (float("inf"), 1),
    ]:
        with pytest.raises(ValueError):
            surface.volatility(strike, time)


def test_refused_midpoints_retain_status_without_using_supplied_iv():
    bad = quote(120).model_copy(update={"bid": Decimal("101"), "ask": Decimal("101")})
    upper = quote(130).model_copy(update={"bid": Decimal("100"), "ask": Decimal("100")})
    surface = build((quote(90), quote(100), quote(110), bad, upper))
    assert [p.source for p in surface.points[-2:]] == ["REFUSED", "REFUSED"]
    assert [p.status for p in surface.points[-2:]] == ["invalid_midpoint", "upper_bound"]
    assert all(p.volatility is None for p in surface.points[-2:])
    assert surface.observations[-2:] == (bad, upper)
    with pytest.raises(ValueError, match="support"):
        surface.volatility(120, 1)
    all_refused = build((bad, upper))
    with pytest.raises(ValueError, match="support"):
        all_refused.volatility(125, 1)


def test_calendar_and_repriced_strike_diagnostics_do_not_repair():
    observations = tuple(
        quote(k, days, sigma) for days, sigma in [(365, 0.8), (730, 0.1)] for k in (90, 100, 110)
    )
    surface = build(observations)
    diagnostic = surface.diagnostics()
    assert diagnostic["calendar_checks"] == 3
    assert len(diagnostic["calendar_violations"]) == 3
    assert all(
        v["later_total_variance"] < v["earlier_total_variance"]
        for v in diagnostic["calendar_violations"]
    )
    assert not diagnostic["arbitrage_free"]
    assert "not arbitrage-free" in diagnostic["label"]
    assert surface.volatility(100, 1) == pytest.approx(0.8)
    assert surface.volatility(100, 2) == pytest.approx(0.1)
    assert surface.volatility(100, 1.5) == pytest.approx(((0.64 + 0.02) / 2 / 1.5) ** 0.5)
    butterfly = build((quote(90, sigma=0.1), quote(100, sigma=1), quote(110, sigma=0.1)))
    shape = butterfly.diagnostics()["strike_checks"][0]
    assert not shape["is_convex"]
    assert shape["convexity_violations"] == (1,)
    assert "sampled" in diagnostic["limitations"]


def test_numeric_grid_collapse_and_bounded_input_consumption():
    from itertools import repeat

    first = quote()
    other = first.model_copy(
        update={
            "contract": first.contract.model_copy(
                update={"contract_id": "NSE:NEAR", "strike": Decimal("100.000000000000000000001")}
            )
        }
    )
    with pytest.raises(ValueError, match="collapse"):
        build((first, other))
    with pytest.raises(ValueError, match="2048"):
        build(repeat(first))


def test_utc_dst_fold_cutoff_and_snapshot_provenance_validation():
    from zoneinfo import ZoneInfo

    from quantum.research.options.surface import build_surface

    zone = ZoneInfo("America/New_York")
    early = datetime(2024, 11, 3, 1, 50, tzinfo=zone, fold=0)
    later = datetime(2024, 11, 3, 1, 10, tzinfo=zone, fold=1)
    o = quote(days=730).model_copy(update={"exchange_timestamp": later, "receive_timestamp": later})
    with pytest.raises(ValueError, match="future"):
        build_surface((o,), early, rate=0, max_age_seconds=1e8)
    with pytest.raises(ValueError, match="stale"):
        build_surface((o,), later + timedelta(hours=2), rate=0, max_age_seconds=30)
    surface = build_surface((o,), later, rate=0, max_age_seconds=0)
    assert surface.as_of == later.astimezone(UTC)
    nonsynthetic = PROV.model_copy(update={"synthetic": False})
    different = quote(110).model_copy(update={"provenance": nonsynthetic})
    with pytest.raises(ValueError, match="provenance"):
        build((quote(), different))


def test_exact_identity_survives_decimal_context_and_unpriced_metadata():
    from decimal import localcontext

    from quantum.research.options.providers import OptionDataset

    o = quote().model_copy(update={"spot": Decimal("100.000000000000000000001")})
    surface = build((o,))
    assert surface.dataset_version == OptionDataset((o,), PROV).dataset_version
    with localcontext() as context:
        context.prec = 22
        assert build((o,)).dataset_version == surface.dataset_version
    different = o.model_copy(update={"spot": Decimal("100.000000000000000000002")})
    assert build((different,)).dataset_version != surface.dataset_version


def test_midpoint_derived_knots_and_immutable_provenance():
    from dataclasses import FrozenInstanceError

    from quantum.research.options.providers import OptionDataset

    observations = (quote(90), quote(100), quote(110))
    surface = build(observations)
    for o in observations:
        assert surface.volatility(float(o.contract.strike), 1.0) == pytest.approx(0.2, abs=1e-9)
    assert surface.observations == observations
    assert surface.dataset_version == OptionDataset(observations, PROV).dataset_version
    assert surface.provenance == PROV and surface.synthetic
    assert all(p.source == "MIDPOINT_DERIVED" for p in surface.points)
    assert all(
        p.supplied_iv == 0.9 and p.supplied_iv_status == "SUPPLIED_UNVERIFIED"
        for p in surface.points
    )
    with pytest.raises(FrozenInstanceError):
        surface.rate = 2
