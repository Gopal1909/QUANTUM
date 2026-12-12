from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from quantum.execution.models import Order


def order(key="one", side="BUY", quantity=10, **kwargs):
    return Order(
        order_id=key,
        strategy="test",
        instrument="NSE:SYNTH_A",
        side=side,
        quantity=quantity,
        submitted_at=datetime(2024, 1, 1, 15, 30, tzinfo=ZoneInfo("Asia/Kolkata")),
        **kwargs,
    )


def state(**kwargs):
    now = datetime(2024, 1, 1, 15, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
    result = dict(
        now=now,
        last_market_at=now,
        reference_price=100,
        cash=10000,
        equity=10000,
        positions={},
        marks={"NSE:SYNTH_A": 100},
        pending=(),
    )
    result.update(kwargs)
    return result


def test_risk_accepts_fully_funded_order_and_counts_pending_cash_and_exposure():
    from quantum.risk.engine import Reservation, RiskGate, RiskLimits

    gate = RiskGate(RiskLimits(max_position_weight=0.5, max_gross_exposure=0.6))
    assert gate.check(order(), price=100, fees=1, **state()) is None
    pending = (Reservation(order=order("pending", quantity=50), remaining=50, price=100, fees=1),)
    assert gate.check(order(), price=100, fees=1, **state(pending=pending)) == "POSITION_EXPOSURE"
    assert gate.check(order(quantity=30), price=100, fees=1, **state(cash=2000)) == "CASH"


@pytest.mark.parametrize(
    "changes,expected",
    [
        (
            {"last_market_at": datetime(2024, 1, 1, 15, 28, tzinfo=ZoneInfo("Asia/Kolkata"))},
            "STALE_DATA",
        ),
        ({"last_market_at": datetime(2024, 1, 2, tzinfo=ZoneInfo("Asia/Kolkata"))}, "FUTURE_DATA"),
        ({"reference_price": 90}, "PRICE_DEVIATION"),
        ({"marks": {}}, "MISSING_MARK"),
        ({"equity": float("nan")}, "INVALID_STATE"),
    ],
)
def test_risk_fail_closed_on_invalid_market_state(changes, expected):
    from quantum.risk.engine import RiskGate, RiskLimits

    assert RiskGate(RiskLimits()).check(order(), price=100, fees=0, **state(**changes)) == expected


def test_sells_cannot_short_or_spend_unfilled_sell_proceeds():
    from quantum.risk.engine import Reservation, RiskGate, RiskLimits

    gate = RiskGate(RiskLimits())
    pending = (
        Reservation(order=order("sale", side="SELL", quantity=8), remaining=8, price=100, fees=0),
    )
    assert (
        gate.check(
            order(side="SELL", quantity=5),
            price=100,
            fees=0,
            **state(positions={"NSE:SYNTH_A": 10}, pending=pending),
        )
        == "POSITION"
    )
    assert (
        gate.check(
            order(quantity=1),
            price=100,
            fees=1,
            **state(cash=0, positions={"NSE:SYNTH_A": 10}, pending=pending),
        )
        == "CASH"
    )


def test_kill_and_loss_circuit_require_explicit_manual_reset():
    from quantum.risk.engine import RiskGate, RiskLimits

    gate = RiskGate(RiskLimits(max_drawdown=0.1, max_daily_loss=0.02))
    now = state()["now"]
    gate.observe(10000, now)
    gate.observe(9700, now + timedelta(minutes=1))
    assert gate.halted
    assert gate.check(order(), price=100, fees=0, **state()) == "DAILY_LOSS"
    gate.observe(11000, now + timedelta(days=1))
    assert gate.halted
    with pytest.raises(ValueError):
        gate.manual_reset(approved_by="")
    gate.manual_reset(approved_by="human-review")
    gate.observe(11000, now + timedelta(days=1))
    assert not gate.halted
    gate.kill("manual kill")
    assert gate.check(order(), price=100, fees=0, **state()) == "manual kill"


def test_daily_loss_includes_overnight_gap_from_previous_marked_equity():
    from quantum.risk.engine import RiskGate, RiskLimits

    gate = RiskGate(RiskLimits(max_daily_loss=0.03, max_drawdown=0.5))
    now = state()["now"]
    gate.observe(10000, now)
    gate.observe(9500, now + timedelta(days=1))
    assert gate.halted
    assert gate.check(order(), price=100, fees=0, **state()) == "DAILY_LOSS"
