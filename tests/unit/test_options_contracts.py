from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

T = datetime(2024, 1, 2, 15, 30, tzinfo=ZoneInfo("Asia/Kolkata"))


def contract_fields():
    return dict(
        contract_id="NSE:SYNTH_C100",
        underlying="NSE:SYNTH",
        option_type="CALL",
        strike="100",
        expiry=T + timedelta(days=30),
        exercise_style="EUROPEAN",
        settlement="CASH",
        multiplier="50",
        lot_size=1,
        tick_size="0.05",
        currency="INR",
    )


def test_contract_validated_immutable_specifications():
    from quantum.research.options.models import OptionContract

    c = OptionContract(**contract_fields())
    assert c.strike == Decimal("100") and c.multiplier == Decimal("50")
    assert c.time_to_expiry(T) == pytest.approx(30 / 365)
    assert c.time_to_expiry(c.expiry + timedelta(seconds=1)) == 0
    for updates in (
        {"strike": 0},
        {"multiplier": 0},
        {"lot_size": True},
        {"tick_size": -1},
        {"expiry": T.replace(tzinfo=None)},
        {"exercise_style": "INVALID"},
    ):
        with pytest.raises(ValueError):
            OptionContract(**(contract_fields() | updates))


def test_quote_requires_full_provenance_and_known_time():
    from quantum.data.models import Provenance
    from quantum.research.options.models import OptionContract, OptionObservation

    c = OptionContract(**contract_fields())
    prov = Provenance(
        source="synthetic-options-fixture", license="test-only", retrieved_at=T, synthetic=True
    )
    fields = dict(
        contract=c,
        spot="100",
        bid="4.95",
        ask="5.05",
        last="5",
        volume=10,
        open_interest=20,
        implied_volatility=0.2,
        exchange_timestamp=T,
        receive_timestamp=T,
        provenance=prov,
    )
    o = OptionObservation(**fields)
    assert o.synthetic is True and o.mid == Decimal("5.00")
    o.require_available(T, max_age_seconds=10)
    with pytest.raises(ValueError, match="stale"):
        o.require_available(T + timedelta(seconds=11), max_age_seconds=10)
    for updates in (
        {"spot": None},
        {"bid": -1},
        {"ask": "4.90"},
        {"receive_timestamp": T - timedelta(seconds=1)},
        {"implied_volatility": float("nan")},
        {"implied_volatility": -0.1},
        {
            "exchange_timestamp": c.expiry + timedelta(seconds=1),
            "receive_timestamp": c.expiry + timedelta(seconds=1),
        },
        {"volume": True},
        {"bid": "4.951"},
    ):
        with pytest.raises(ValueError):
            OptionObservation(**(fields | updates))
    # Missing IV is explicit uncomputed state; never silently replaced by zero.
    missing = OptionObservation(**(fields | {"implied_volatility": None}))
    assert missing.iv_status == "MISSING"
    with pytest.raises(ValueError, match="future|available"):
        o.require_available(T - timedelta(seconds=1), max_age_seconds=10)
