from datetime import UTC
from decimal import Decimal

import pytest

from quantum.execution.models import Side


def test_partial_fills_weighted_cost_gross_pnl_and_decimal_nav_identity():
    from quantum.portfolio import Account, Position

    account = Account(Decimal("1000.00"))
    assert account.initial_cash == account.cash == Decimal("1000.00")
    assert account.realized_pnl == account.total_fees == Decimal("0")
    assert account.positions == account.quantities() == {}
    assert account.nav({}) == Decimal("1000.00")
    assert account.unrealized_pnl({}) == Decimal("0")

    assert account.apply_fill("buy-part-1", "NSE:SYNTH_A", Side.BUY, 2, "10.10", "0.01")
    assert account.cash == Decimal("979.79")
    assert account.positions["NSE:SYNTH_A"] == Position(2, Decimal("10.10"))
    assert account.apply_fill("buy-part-2", "NSE:SYNTH_A", "BUY", 3, 10.2, Decimal("0.02"))
    assert account.cash == Decimal("949.17")
    assert account.positions["NSE:SYNTH_A"] == Position(5, Decimal("10.16"))
    assert account.apply_fill("sell-part-1", "NSE:SYNTH_A", "SELL", 2, "11", "0.03")
    assert account.positions["NSE:SYNTH_A"] == Position(3, Decimal("10.16"))
    assert account.quantities() == {"NSE:SYNTH_A": 3}
    assert account.cash == Decimal("971.14")
    assert account.realized_pnl == Decimal("1.68")
    assert account.total_fees == Decimal("0.06")
    marks = {"NSE:SYNTH_A": "12"}
    assert account.unrealized_pnl(marks) == Decimal("5.52")
    assert account.nav(marks) == Decimal("1007.14")
    assert account.nav(marks) - account.initial_cash == (
        account.realized_pnl + account.unrealized_pnl(marks) - account.total_fees
    )
    assert all(
        isinstance(value, Decimal)
        for value in (
            account.cash,
            account.initial_cash,
            account.realized_pnl,
            account.total_fees,
            account.nav(marks),
            account.unrealized_pnl(marks),
        )
    )

    assert account.apply_fill("sell-part-2", "NSE:SYNTH_A", "SELL", 3, "9.16")
    assert account.positions == account.quantities() == {}
    assert account.cash == account.nav({}) == Decimal("998.62")
    assert account.realized_pnl == Decimal("-1.32")
    assert account.unrealized_pnl({}) == Decimal("0")


def snapshot(account):
    return (account.cash, account.realized_pnl, account.total_fees, account.positions)


def test_duplicate_fill_is_idempotent_even_after_position_is_closed():
    from quantum.portfolio import Account

    account = Account("100")
    account.apply_fill("buy", "NSE:SYNTH_A", "BUY", 2, "10", ".01")
    account.apply_fill("sell", "NSE:SYNTH_A", "SELL", 2, "11")
    before = snapshot(account)
    assert account.apply_fill("buy", "NSE:SYNTH_A", Side.BUY, 2, Decimal("10"), 0.01) is False
    assert account.apply_fill("sell", "NSE:SYNTH_A", "SELL", 2, "11") is False
    assert snapshot(account) == before
    for changes in (
        {"instrument": "NSE:SYNTH_B"},
        {"side": "SELL"},
        {"quantity": 1},
        {"price": "10.01"},
        {"fees": "0.02"},
    ):
        fields = dict(
            fill_id="buy", instrument="NSE:SYNTH_A", side="BUY", quantity=2, price="10", fees=".01"
        )
        with pytest.raises(ValueError, match="conflicting"):
            account.apply_fill(**(fields | changes))
        assert snapshot(account) == before


@pytest.mark.parametrize(
    "changes",
    [
        {"fill_id": " "},
        {"fill_id": True},
        {"instrument": " "},
        {"instrument": 7},
        {"side": "buy"},
        {"side": True},
        {"quantity": 0},
        {"quantity": -1},
        {"quantity": True},
        {"quantity": 1.5},
        {"quantity": "1"},
        {"price": 0},
        {"price": -1},
        {"price": True},
        {"price": "NaN"},
        {"price": float("inf")},
        {"price": "-Infinity"},
        {"price": "bad"},
        {"fees": -1},
        {"fees": False},
        {"fees": "NaN"},
        {"fees": float("inf")},
        {"fees": "-Infinity"},
        {"fees": "bad"},
        {"fees": None},
    ],
)
def test_invalid_fill_is_atomic_and_does_not_consume_id(changes):
    from quantum.portfolio import Account

    account = Account("100")
    fields = dict(
        fill_id="candidate",
        instrument="NSE:SYNTH_A",
        side="BUY",
        quantity=1,
        price="10",
        fees="0.01",
    )
    before = snapshot(account)
    with pytest.raises(ValueError):
        account.apply_fill(**(fields | changes))
    assert snapshot(account) == before
    assert account.apply_fill(**fields) is True


def test_unfunded_buy_short_sell_and_fees_over_cash_are_atomic():
    from quantum.portfolio import Account

    account = Account("10.00")
    for side, quantity, price, fees in (
        ("BUY", 1, "10", ".01"),
        ("SELL", 1, "10", "0"),
    ):
        before = snapshot(account)
        with pytest.raises(ValueError):
            account.apply_fill("failed", "NSE:SYNTH_A", side, quantity, price, fees)
        assert snapshot(account) == before
    assert account.apply_fill("failed", "NSE:SYNTH_A", "BUY", 1, "10") is True
    assert account.cash == Decimal("0.00")
    for quantity, fees in ((2, "0"), (1, "11")):
        before = snapshot(account)
        with pytest.raises(ValueError):
            account.apply_fill("sell", "NSE:SYNTH_A", "SELL", quantity, "10", fees)
        assert snapshot(account) == before
    assert account.apply_fill("sell", "NSE:SYNTH_A", "SELL", 1, "10") is True


@pytest.mark.parametrize("cash", [-1, True, None, "NaN", "Infinity", "-Infinity", "bad"])
def test_invalid_initial_cash_is_rejected(cash):
    from quantum.portfolio import Account

    with pytest.raises(ValueError):
        Account(cash)


def test_public_balances_and_position_snapshots_cannot_mutate_account():
    from quantum.portfolio import Account

    account = Account("100")
    account.apply_fill("buy", "NSE:SYNTH_A", "BUY", 1, "10")
    before = snapshot(account)
    account.positions.clear()
    account.quantities().clear()
    for field in ("cash", "initial_cash", "realized_pnl", "total_fees", "positions"):
        with pytest.raises(AttributeError):
            setattr(account, field, 0)
    with pytest.raises(AttributeError):
        account.positions["NSE:SYNTH_A"].quantity = 100
    assert snapshot(account) == before


@pytest.mark.parametrize("method", ["nav", "unrealized_pnl"])
@pytest.mark.parametrize("mark", [None, "NaN", "Infinity", "-Infinity", True, -1, "bad"])
def test_valuation_requires_every_open_holding_to_have_a_valid_mark(method, mark):
    from quantum.portfolio import Account

    account = Account("100")
    account.apply_fill("a", "NSE:SYNTH_A", "BUY", 1, "10")
    account.apply_fill("b", "NSE:SYNTH_B", "BUY", 2, "20")
    marks = {"NSE:SYNTH_A": "12"}
    if mark is not None:
        marks["NSE:SYNTH_B"] = mark
    before = snapshot(account)
    with pytest.raises(ValueError):
        getattr(account, method)(marks)
    assert snapshot(account) == before


def test_multiple_holdings_accept_zero_mark_without_liquidating_and_ignore_unused_marks():
    from quantum.portfolio import Account

    assert Account(0).cash == Decimal("0")
    account = Account("100")
    account.apply_fill("a", "NSE:SYNTH_A", "BUY", 1, "10", ".01")
    account.apply_fill("b", "NSE:SYNTH_B", "BUY", 2, "20", ".02")
    before = snapshot(account)
    marks = {"NSE:SYNTH_A": "12", "NSE:SYNTH_B": 0, "UNHELD": "NaN"}
    assert account.nav(marks) == Decimal("61.97")
    assert account.unrealized_pnl(marks) == Decimal("-38")
    assert account.nav(marks) - account.initial_cash == (
        account.realized_pnl + account.unrealized_pnl(marks) - account.total_fees
    )
    assert snapshot(account) == before


def test_synthetic_schedule_total_is_debited_once_for_each_partial_execution():
    from datetime import datetime

    from quantum.execution.costs import CostSchedule
    from quantum.portfolio import Account

    account = Account("1000")
    schedule = CostSchedule.synthetic_example()
    when = datetime(2024, 1, 2, tzinfo=UTC)
    fees = schedule.charges(2, "100", "BUY", when)["total"]
    assert account.apply_fill("part-1", "NSE:SYNTH_A", "BUY", 2, "100", fees)
    assert not account.apply_fill("part-1", "NSE:SYNTH_A", "BUY", 2, "100", fees)
    assert account.apply_fill("part-2", "NSE:SYNTH_A", "BUY", 2, "100", fees)
    assert account.cash == Decimal("600") - 2 * fees
    assert account.total_fees == 2 * fees
