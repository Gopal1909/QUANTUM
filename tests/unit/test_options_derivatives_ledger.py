"""Synthetic long-option accounting, independent of the cash-equity account."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from quantum.research.options.models import OptionContract

D = Decimal
T = datetime(2024, 1, 2, 10, tzinfo=UTC)


def contract(**updates):
    fields = dict(
        contract_id="NSE:SYNTH_C100",
        underlying="NSE:SYNTH",
        option_type="CALL",
        strike=D("100"),
        expiry=T + timedelta(days=30),
        exercise_style="EUROPEAN",
        settlement="CASH",
        multiplier=D("50"),
        lot_size=2,
        tick_size=D("0.05"),
        currency="INR",
    )
    return OptionContract(**(fields | updates))


INITIAL_CASH = D("10000")


def ledger(cash=INITIAL_CASH, **kwargs):
    from quantum.research.options.ledger import DerivativesLedger

    return DerivativesLedger(cash, synthetic=True, **kwargs)


def fill(book, identity="buy", **updates):
    fields = dict(
        contract=contract(),
        side="BUY",
        quantity=2,
        premium=D("5"),
        fees=D("2"),
        timestamp=T,
        source="synthetic-fill-fixture",
    )
    return book.apply_fill(identity, **(fields | updates))


def test_funded_premium_multiplier_and_explicit_synthetic_capital():
    from quantum.research.options.ledger import DerivativesLedger

    book = ledger()
    assert fill(book) is True
    assert book.cash == D("9498")
    assert book.positions["NSE:SYNTH_C100"].quantity == 2
    assert book.positions["NSE:SYNTH_C100"].average_cost == D("5")
    assert book.total_fees == D("2")
    assert book.realized_gross == 0
    assert book.synthetic is True and book.currency == "INR"
    with pytest.raises(ValueError, match="synthetic"):
        DerivativesLedger(D("10"))
    with pytest.raises(ValueError, match="synthetic"):
        DerivativesLedger(D("10"), synthetic=False)


def test_weighted_cost_partial_sale_fees_and_replay_after_close():
    book = ledger()
    fill(book)
    fill(book, "buy2", premium=D("7"), fees=D("3"), timestamp=T + timedelta(seconds=1))
    assert book.positions["NSE:SYNTH_C100"].average_cost == D("6")
    fill(book, "sell", side="SELL", premium=D("8"), fees=D("4"), timestamp=T + timedelta(seconds=2))
    assert book.realized_gross == D("200")
    assert book.cash == D("9591")
    fill(
        book, "close", side="SELL", premium=D("4"), fees=D("1"), timestamp=T + timedelta(seconds=3)
    )
    assert book.positions == {}
    assert book.cash == D("9990")
    assert book.total_fees == D("10")
    assert book.realized_gross == 0
    assert fill(book) is False
    with pytest.raises(ValueError, match="conflicting"):
        fill(book, premium=D("6"))


def test_failed_funding_and_short_sale_are_atomic_and_ids_retryable():
    book = ledger(D("501"))
    with pytest.raises(ValueError, match="cash"):
        fill(book)
    assert book.cash == D("501") and book.positions == {} and book.total_fees == 0
    assert fill(book, fees=D("1")) is True
    with pytest.raises(ValueError, match="short"):
        fill(book, "sell", side="SELL", quantity=4)
    assert fill(book, "sell", side="SELL", premium=D("0"), fees=D("0")) is True
    assert book.cash == 0 and book.positions == {}


@pytest.mark.parametrize("bad", [True, 1.2, "10", D("NaN"), D("Infinity"), D("-1")])
def test_initial_cash_requires_exact_nonnegative_decimal(bad):
    with pytest.raises(ValueError, match="Decimal"):
        ledger(bad)


@pytest.mark.parametrize(
    "updates",
    [
        {"quantity": True},
        {"quantity": 1},
        {"quantity": -2},
        {"quantity": 2.0},
        {"premium": 5.0},
        {"premium": True},
        {"premium": D("NaN")},
        {"premium": D("-1")},
        {"premium": D("5.01")},
        {"fees": D("Infinity")},
        {"fees": -1},
        {"side": "SHORT"},
        {"timestamp": T.replace(tzinfo=None)},
        {"timestamp": T + timedelta(days=30)},
        {"source": " "},
        {"contract": contract(currency="USD")},
        {"contract": contract(exercise_style="AMERICAN")},
        {"contract": contract(settlement="PHYSICAL")},
        {"contract": contract().model_copy(update={"multiplier": True})},
        {"contract": contract().model_copy(update={"expiry": T.replace(tzinfo=None)})},
    ],
)
def test_invalid_fill_is_atomic(updates):
    book = ledger()
    with pytest.raises(ValueError):
        fill(book, **updates)
    assert book.cash == book.initial_cash and not book.positions
    assert book.total_fees == book.realized_gross == 0
    assert fill(book) is True


def test_contract_identity_persists_after_closing_and_time_is_chronological():
    book = ledger()
    fill(book)
    fill(book, "close", side="SELL", timestamp=T + timedelta(seconds=1))
    with pytest.raises(ValueError, match="contract"):
        fill(
            book,
            "changed",
            contract=contract(multiplier=D("100")),
            timestamp=T + timedelta(seconds=2),
        )
    with pytest.raises(ValueError, match="chronological"):
        fill(book, "backdated")
    assert fill(book) is False


def test_explicit_resource_limits_allow_replay_but_no_extra_fills():
    book = ledger(max_fills=1, max_contracts=1, max_quantity=2)
    fill(book)
    assert fill(book) is False
    with pytest.raises(ValueError, match="limit"):
        fill(book, "second")


def mark(**updates):
    from quantum.research.options.ledger import OptionMark

    fields = dict(
        contract=contract(),
        premium=D("6"),
        timestamp=T,
        available_at=T,
        source="synthetic-mark-fixture",
        evidence_class="SYNTHETIC",
    )
    return OptionMark(**(fields | updates))


def test_snapshot_complete_marks_reconcile_gross_pnl_and_preserve_evidence():
    from dataclasses import FrozenInstanceError

    book = ledger()
    fill(book)
    result = book.snapshot(as_of=T, marks=[mark()], max_age=timedelta(0))
    assert result.nav == D("10098")
    assert result.unrealized_gross == D("100")
    assert result.nav - book.initial_cash == (
        result.realized_gross + result.unrealized_gross - result.total_fees
    )
    assert result.marks == (mark(),)
    assert result.evidence_class == "SYNTHETIC_SIMULATION"
    assert result.initial_cash == book.initial_cash and result.currency == "INR"
    with pytest.raises(FrozenInstanceError):
        result.nav = D("0")
    with pytest.raises(FrozenInstanceError):
        result.positions[0].quantity = 0
    book.positions.clear()
    assert book.positions


@pytest.mark.parametrize(
    "updates",
    [
        {"timestamp": T + timedelta(microseconds=1), "available_at": T + timedelta(microseconds=1)},
        {"available_at": T + timedelta(microseconds=1)},
        {"timestamp": T - timedelta(microseconds=1)},
        {"contract": contract(multiplier=D("100"))},
    ],
)
def test_snapshot_rejects_future_stale_or_wrong_contract_marks(updates):
    book = ledger()
    fill(book)
    with pytest.raises(ValueError):
        book.snapshot(as_of=T, marks=[mark(**updates)], max_age=timedelta(0))
    assert book.cash == D("9498")


def test_snapshot_requires_exact_coverage_and_refuses_expired_holdings_without_settlement():
    book = ledger()
    fill(book)
    for marks in ([], [mark(), mark()], [mark(contract=contract(contract_id="NSE:OTHER"))]):
        with pytest.raises(ValueError):
            book.snapshot(as_of=T, marks=marks, max_age=timedelta(seconds=1))
    with pytest.raises(ValueError, match="settlement"):
        book.snapshot(as_of=contract().expiry, marks=[mark()], max_age=timedelta(days=40))
    with pytest.raises(ValueError):
        book.snapshot(as_of=T - timedelta(seconds=1), marks=[], max_age=timedelta(0))
    for age in (True, 1.0, timedelta(seconds=-1)):
        with pytest.raises(ValueError):
            book.snapshot(as_of=T, marks=[mark()], max_age=age)


@pytest.mark.parametrize(
    "updates",
    [
        {"premium": 6.0},
        {"premium": D("NaN")},
        {"premium": D("-1")},
        {"timestamp": T.replace(tzinfo=None)},
        {"available_at": T - timedelta(seconds=1)},
        {"source": " "},
        {"evidence_class": "OBSERVED"},
        {"evidence_class": "THEORETICAL"},
    ],
)
def test_mark_requires_explicit_synthetic_evidence_and_valid_exact_values(updates):
    with pytest.raises(ValueError):
        mark(**updates)


def test_accounting_does_not_inherit_ambient_decimal_precision_or_traps():
    from decimal import Inexact, localcontext

    with localcontext() as ctx:
        ctx.prec = 3
        ctx.traps[Inexact] = True
        book = ledger()
        fill(book)
        fill(book, "second", quantity=4, premium=D("7"))
        fill(book, "partial", side="SELL", premium=D("8"))
        result = book.snapshot(as_of=T, marks=[mark()], max_age=timedelta(0))
    assert result.cash == D("8894")
    with localcontext() as ctx:
        ctx.prec = 110
        assert abs(
            result.nav
            - result.initial_cash
            - result.realized_gross
            - result.unrealized_gross
            + result.total_fees
        ) < D("1e-70")


@pytest.mark.parametrize(
    ("cash", "multiplier"),
    [
        (D("10000"), D("50")),
        (D("999999999999999999999999e12"), D("999999999999999999999998e12")),
    ],
    ids=["ordinary", "large-valid"],
)
def test_partial_allocation_precision_contract_against_exact_rationals(cash, multiplier):
    c = contract(option_type="PUT", multiplier=multiplier, lot_size=1)
    book = ledger(cash)
    for identity, side, quantity, premium in (
        ("first", "BUY", 1, D(".05")),
        ("second", "BUY", 2, D(".10")),
        ("partial", "SELL", 1, D(".10")),
    ):
        assert fill(
            book,
            identity,
            contract=c,
            side=side,
            quantity=quantity,
            premium=premium,
            fees=D("0"),
        )
    result = book.snapshot(
        as_of=T, marks=[mark(contract=c, premium=D(".10"))], max_age=timedelta(0)
    )
    m = Fraction(multiplier)
    initial = Fraction(cash)
    exact_basis = m / 6
    exact_realized = m / 60
    exact_unrealized = m / 30
    exact_cash = initial - 3 * m / 20
    exact_nav = initial + m / 20
    realized_error = Fraction(result.realized_gross) - exact_realized
    residual = (
        Fraction(result.nav)
        - initial
        - Fraction(result.realized_gross)
        - Fraction(result.unrealized_gross)
        + Fraction(result.total_fees)
    )
    assert result.positions[0].quantity == 2
    assert result.total_fees == 0
    assert Fraction(result.cash) == exact_cash
    assert Fraction(result.nav) == exact_nav
    if cash == D("999999999999999999999999e12"):
        assert realized_error == -Fraction(1, 3 * 10**61)
        assert residual == -Fraction(3, 10**61)
    # The old fixed bound fails for valid large notionals; preserve that evidence.
    old_absolute_bound = Fraction(D("1e-70"))
    if cash == D("999999999999999999999999e12"):
        assert abs(realized_error) > old_absolute_bound
        assert abs(residual) > old_absolute_bound
    else:
        assert abs(realized_error) < old_absolute_bound
        assert abs(residual) < old_absolute_bound

    # Documented three-fill budget: 32 ulps at the monetary operand scale.
    # Compute scale and its decade with exact rationals, independently of the
    # ambient Decimal context, just like the reference comparisons above.
    scale = max(Fraction(1), initial, 7 * m / 20, m / 5)
    decade = 0
    while scale >= 10:
        scale /= 10
        decade += 1
    tolerance = 32 * Fraction(10) ** (decade - 95)
    for actual, reference in (
        (result.cash, exact_cash),
        (result.nav, exact_nav),
        (result.realized_gross, exact_realized),
        (result.positions[0].cost_basis, exact_basis),
        (result.unrealized_gross, exact_unrealized),
    ):
        assert abs(Fraction(actual) - reference) <= tolerance
    assert abs(residual) <= tolerance


def test_decimal_resources_and_utc_fold_boundaries():
    import pandas as pd

    book = ledger()
    for updates in (
        {"premium": D("1e100")},
        {"premium": D("1e-100")},
        {"timestamp": pd.Timestamp(T) + pd.Timedelta(1, "ns")},
    ):
        with pytest.raises(ValueError):
            fill(book, **updates)
    assert fill(book)
    from zoneinfo import ZoneInfo

    zone = ZoneInfo("America/New_York")
    first = datetime(2024, 11, 3, 1, 30, tzinfo=zone, fold=0)
    second = first.replace(fold=1)
    c = contract(expiry=second + timedelta(days=2))
    other = ledger()
    fill(other, contract=c, timestamp=second)
    with pytest.raises(ValueError, match="chronological"):
        fill(other, "old", contract=c, timestamp=first)


def test_contract_identifier_resource_bound_is_atomic():
    book = ledger()
    with pytest.raises(ValueError, match="256"):
        fill(book, contract=contract(contract_id="NSE:" + "X" * 300))
    assert fill(book)


def test_multiple_contract_marks_and_sale_fee_funding_reconcile():
    book = ledger()
    c2 = contract(contract_id="NSE:PUT", option_type="PUT", multiplier=D("10"))
    fill(book)
    fill(book, "put", contract=c2, premium=D("10"))
    fill(book, "partial", quantity=2, side="SELL", premium=D("8"))
    result = book.snapshot(as_of=T, marks=[mark(contract=c2, premium=D("9"))], max_age=timedelta(0))
    assert result.nav - result.initial_cash == (
        result.realized_gross + result.unrealized_gross - result.total_fees
    )
    assert result.realized_gross == D("300") and result.unrealized_gross == D("-20")
    fill(book, "putclose", contract=c2, side="SELL", premium=D("0"), fees=D("0"))
    empty = book.snapshot(as_of=T, marks=[], max_age=timedelta(0))
    assert empty.nav == book.cash and empty.unrealized_gross == 0
    assert empty.nav - empty.initial_cash == empty.realized_gross - empty.total_fees
    poor = ledger(D("500"))
    fill(poor, fees=D("0"))
    with pytest.raises(ValueError, match="cash"):
        fill(poor, "fee", side="SELL", fees=D("501"))
    assert fill(poor, "fee", side="SELL", fees=D("500"))
    assert poor.cash == 0 and not poor.positions
