from datetime import datetime
from zoneinfo import ZoneInfo

import pytest


def test_order_is_immutable_and_market_order_has_no_limit_price():
    from quantum.execution.models import Order, OrderType, Side

    order = Order(
        order_id="o1",
        strategy="s1",
        instrument="NSE:SYNTH_A",
        side=Side.BUY,
        quantity=10,
        submitted_at=datetime(2024, 1, 1, 15, 30, tzinfo=ZoneInfo("Asia/Kolkata")),
    )
    assert order.order_type == OrderType.MARKET
    assert order.limit_price is None
    with pytest.raises(ValueError):
        order.quantity = 20


@pytest.mark.parametrize(
    "changes",
    [
        {"quantity": 0},
        {"quantity": -1},
        {"quantity": 1.5},
        {"quantity": True},
        {"submitted_at": datetime(2024, 1, 1)},
        {"instrument": "SYNTH_A"},
        {"order_type": "LIMIT"},
        {"order_type": "STOP"},
        {"order_type": "MARKET", "limit_price": 100},
        {"limit_price": float("nan")},
    ],
)
def test_invalid_orders_are_rejected(changes):
    from quantum.execution.models import Order

    fields = dict(
        order_id="o1",
        strategy="s1",
        instrument="NSE:SYNTH_A",
        side="BUY",
        quantity=10,
        submitted_at=datetime(2024, 1, 1, tzinfo=ZoneInfo("Asia/Kolkata")),
    )
    fields.update(changes)
    with pytest.raises(ValueError):
        Order(**fields)


def test_limit_and_stop_orders_require_positive_matching_trigger_prices():
    from quantum.execution.models import Order

    fields = dict(
        order_id="o1",
        strategy="s1",
        instrument="NSE:SYNTH_A",
        side="SELL",
        quantity=10,
        submitted_at=datetime(2024, 1, 1, tzinfo=ZoneInfo("Asia/Kolkata")),
    )
    assert Order(**fields, order_type="LIMIT", limit_price=99).limit_price == 99
    assert Order(**fields, order_type="STOP", stop_price=90).stop_price == 90
    with pytest.raises(ValueError):
        Order(**fields, order_type="LIMIT", limit_price=99, stop_price=90)
