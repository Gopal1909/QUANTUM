"""Explicit synthetic expiry observations and funded European cash settlement."""

from datetime import timedelta
from decimal import Decimal

import pytest
from test_options_derivatives_ledger import T, contract, fill, ledger

D = Decimal


def test_settlement_exact_timestamp_precision_boundaries():
    import pandas as pd

    c = contract()
    for name in ("observation_timestamp", "available_at"):
        with pytest.raises(ValueError):
            observation(**{name: pd.Timestamp(c.expiry) + pd.Timedelta(1, "ns")})
    book = ledger()
    fill(book)
    before = state(book)
    with pytest.raises(ValueError):
        book.settle(
            "expiry",
            c.contract_id,
            observation(),
            as_of=pd.Timestamp(c.expiry) + pd.Timedelta(1, "ns"),
            fees=D("0"),
        )
    assert state(book) == before
    assert book.settle("expiry", c.contract_id, observation(), as_of=c.expiry, fees=D("0"))


def test_settlement_after_partial_sales_retains_gross_cost_identity_under_low_precision():
    from decimal import Inexact, localcontext
    from fractions import Fraction

    c = contract(lot_size=1, multiplier=D("7.25"))
    book = ledger()
    with localcontext() as ctx:
        ctx.prec = 3
        ctx.traps[Inexact] = True
        fill(book, contract=c, quantity=1, premium=D(".05"), fees=D(".1"))
        fill(book, "second", contract=c, quantity=2, premium=D(".10"), fees=D(".2"))
        fill(book, "partial", contract=c, quantity=1, side="SELL", premium=D(".15"), fees=D(".3"))
        assert book.settle("expiry", c.contract_id, observation(c), as_of=c.expiry, fees=D(".4"))
        snap = book.snapshot(as_of=c.expiry, marks=[], max_age=timedelta(0))
    expected_gross = (
        Fraction(2) * Fraction("10.013") + Fraction(".15") - Fraction(".25")
    ) * Fraction("7.25")
    assert abs(Fraction(snap.realized_gross) - expected_gross) < Fraction("1e-85")
    assert snap.total_fees == D("1") and not snap.positions
    assert abs(
        Fraction(snap.nav)
        - Fraction(snap.initial_cash)
        - Fraction(snap.realized_gross)
        + Fraction(snap.total_fees)
    ) < Fraction("1e-85")


def test_no_automatic_settlement_or_trading_at_expiry():
    from test_options_derivatives_ledger import mark

    book = ledger()
    fill(book)
    before = state(book)
    with pytest.raises(ValueError, match="settlement"):
        book.snapshot(as_of=contract().expiry, marks=[mark()], max_age=timedelta(days=31))
    for side in ("BUY", "SELL"):
        for delta in (timedelta(0), timedelta(microseconds=1)):
            with pytest.raises(ValueError, match="expired"):
                fill(book, "expired", side=side, timestamp=contract().expiry + delta)
    assert state(book) == before


def test_exact_replay_conflicts_cross_event_ids_and_settled_no_reopen():
    book = ledger()
    fill(book)
    c = contract()
    obs = observation()
    with pytest.raises(ValueError, match="collision"):
        book.settle("buy", c.contract_id, obs, as_of=c.expiry, fees=D("0"))
    assert book.settle("expiry", c.contract_id, obs, as_of=c.expiry, fees=D("3"))
    before = state(book)
    assert book.settle("expiry", c.contract_id, obs, as_of=c.expiry, fees=D("3")) is False
    for changes in (
        {"fees": D("4")},
        {"as_of": c.expiry + timedelta(seconds=1)},
        {"observation": observation(source="different")},
        {"contract_id": "NSE:OTHER"},
    ):
        args = dict(contract_id=c.contract_id, observation=obs, as_of=c.expiry, fees=D("3"))
        with pytest.raises(ValueError, match="conflicting"):
            book.settle("expiry", **(args | changes))
        assert state(book) == before
    assert fill(book) is False
    with pytest.raises(ValueError, match="collision"):
        fill(book, "expiry")
    with pytest.raises(ValueError, match="settled"):
        fill(book, "reopen")
    with pytest.raises(ValueError, match="held|settled"):
        book.settle("another", c.contract_id, obs, as_of=c.expiry, fees=D("0"))
    with pytest.raises(ValueError):
        book.snapshot(as_of=c.expiry - timedelta(microseconds=1), marks=[], max_age=timedelta(0))


def test_settlement_clock_orders_other_contract_events_and_replays_after_later_events():
    book = ledger()
    c = contract()
    later = c.expiry + timedelta(seconds=2)
    assert fill(book)
    assert book.settle("expiry", c.contract_id, observation(), as_of=later, fees=D("0"))
    other = contract(contract_id="NSE:OTHER", expiry=later + timedelta(days=1))
    with pytest.raises(ValueError, match="chronological"):
        fill(book, "old", contract=other, timestamp=later - timedelta(microseconds=1))
    assert fill(book, "next", contract=other, timestamp=later + timedelta(seconds=1))
    before = state(book)
    assert book.settle("expiry", c.contract_id, observation(), as_of=later, fees=D("0")) is False
    assert state(book) == before
    # Backdated settlement of a still-held contract must not consume its ID.
    second = ledger()
    fill(second)
    fill(second, "later", contract=other, timestamp=later)
    with pytest.raises(ValueError, match="chronological"):
        second.settle("late", c.contract_id, observation(), as_of=c.expiry, fees=D("0"))
    assert second.settle("late", c.contract_id, observation(), as_of=later, fees=D("0"))


def state(book):
    return book.cash, book.positions, book.realized_gross, book.total_fees


@pytest.mark.parametrize(
    "updates",
    [
        {"as_of": T},
        {"as_of": T.replace(tzinfo=None)},
        {"fees": 1},
        {"fees": D("-1")},
        {"fees": D("NaN")},
        {"settlement_id": " "},
        {"contract_id": "NSE:UNKNOWN"},
        {"observation": None},
        {"observation_fields": {"underlying": "NSE:WRONG"}},
        {"observation_fields": {"currency": "USD"}},
        {
            "observation_fields": {
                "observation_timestamp": contract().expiry - timedelta(microseconds=1)
            }
        },
        {
            "observation_fields": {
                "observation_timestamp": contract().expiry + timedelta(microseconds=1),
                "available_at": contract().expiry + timedelta(microseconds=1),
            }
        },
        {"observation_fields": {"available_at": contract().expiry + timedelta(microseconds=1)}},
    ],
)
def test_settlement_validation_is_atomic_and_id_retryable(updates):
    book = ledger()
    fill(book)
    fields = dict(
        settlement_id="expiry",
        contract_id=contract().contract_id,
        observation=observation(**updates.get("observation_fields", {})),
        as_of=contract().expiry,
        fees=D("0"),
    )
    fields.update({k: v for k, v in updates.items() if k != "observation_fields"})
    before = state(book)
    with pytest.raises(ValueError):
        book.settle(**fields)
    assert state(book) == before
    assert book.settle(
        "expiry", contract().contract_id, observation(), as_of=contract().expiry, fees=D("0")
    )


def test_insufficient_settlement_fees_preserves_basis_cash_and_clock():
    book = ledger(D("500"))
    fill(book, fees=D("0"))
    before = state(book)
    with pytest.raises(ValueError, match="cash"):
        book.settle(
            "expiry",
            contract().contract_id,
            observation(price=D("100")),
            as_of=contract().expiry,
            fees=D("1"),
        )
    assert state(book) == before
    # Failed settlement must not advance event time.
    fill(book, "free", premium=D("0"), fees=D("0"), timestamp=T + timedelta(seconds=1))
    assert book.settle(
        "expiry", contract().contract_id, observation(), as_of=contract().expiry, fees=D("2002.6")
    )
    assert book.cash == 0 and not book.positions


def test_settlement_requires_held_position_and_revalidates_forged_observation():
    book = ledger()
    with pytest.raises(ValueError, match="held"):
        book.settle(
            "expiry", contract().contract_id, observation(), as_of=contract().expiry, fees=D("0")
        )
    fill(book)
    obs = observation()
    object.__setattr__(obs, "price", D("NaN"))
    before = state(book)
    with pytest.raises(ValueError):
        book.settle("expiry", contract().contract_id, obs, as_of=contract().expiry, fees=D("0"))
    assert state(book) == before


@pytest.mark.parametrize(
    "updates",
    [
        {"price": 1.0},
        {"price": True},
        {"price": D("NaN")},
        {"price": D("Infinity")},
        {"price": D("-1")},
        {"price": D("1e-13")},
        {"underlying": " "},
        {"currency": "inr"},
        {"source": " "},
        {"evidence_class": "OBSERVED"},
        {"evidence_class": "THEORETICAL"},
        {"observation_timestamp": T.replace(tzinfo=None)},
        {"available_at": T.replace(tzinfo=None)},
        {"available_at": T},
    ],
)
def test_observation_rejects_invalid_evidence(updates):
    with pytest.raises(ValueError):
        observation(**updates)


def test_observation_immutable_and_normalizes_absolute_instants():
    from dataclasses import FrozenInstanceError
    from datetime import UTC, timezone

    expiry = contract().expiry
    offset = timezone(timedelta(hours=5, minutes=30))
    obs = observation(
        observation_timestamp=expiry.astimezone(offset), available_at=expiry.astimezone(offset)
    )
    assert obs.observation_timestamp.tzinfo is UTC
    assert obs.available_at.tzinfo is UTC
    with pytest.raises(FrozenInstanceError):
        obs.price = D("1")


def observation(c=None, **updates):
    from quantum.research.options.ledger import SettlementObservation

    c = c or contract()
    fields = dict(
        underlying=c.underlying,
        currency=c.currency,
        price=D("110.013"),
        observation_timestamp=c.expiry,
        available_at=c.expiry,
        source="synthetic-expiry-fixture",
        evidence_class="SYNTHETIC",
    )
    return SettlementObservation(**(fields | updates))


@pytest.mark.parametrize(
    ("option_type", "price", "proceeds"),
    [
        ("CALL", "110.013", "1001.3"),
        ("PUT", "89.987", "1001.3"),
        ("CALL", "90", "0"),
        ("PUT", "110", "0"),
        ("CALL", "100", "0"),
        ("PUT", "0", "10000"),
    ],
)
def test_settle_full_position_at_unrounded_intrinsic(option_type, price, proceeds):
    c = contract(option_type=option_type)
    book = ledger()
    fill(book, contract=c)
    assert (
        book.settle(
            "expiry", c.contract_id, observation(c, price=D(price)), as_of=c.expiry, fees=D("3")
        )
        is True
    )
    assert book.positions == {}
    assert book.cash == D("9495") + D(proceeds)
    assert book.realized_gross == D(proceeds) - D("500")
    assert book.total_fees == D("5")
    snap = book.snapshot(as_of=c.expiry, marks=[], max_age=timedelta(0))
    assert snap.nav == book.cash and snap.unrealized_gross == 0
    assert snap.nav - snap.initial_cash == snap.realized_gross - snap.total_fees
