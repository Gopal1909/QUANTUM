"""Unit tests for the event-driven local PaperBroker and execution simulation."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from quantum.execution.costs import CostSchedule
from quantum.execution.models import Order, OrderType, Side
from quantum.paper.broker.broker import PaperBroker
from quantum.paper.feed.models import QuoteEvent

T0 = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def make_cost_schedule():
    return CostSchedule(
        version="v1_paper",
        effective_from=datetime(2025, 1, 1).date(),
        effective_to=datetime(2030, 1, 1).date(),
        source="test_costs",
        synthetic=True,
        brokerage_bps=Decimal("5"),  # 5 bps
    )


def make_quote(bid="100.00", ask="100.10", bid_size=500, ask_size=500, lag=5):
    return QuoteEvent(
        instrument="NSE:TCS",
        event_ts=T0 + timedelta(seconds=1),
        received_ts=T0 + timedelta(seconds=1, milliseconds=lag),
        sequence_number=1,
        source="paper_feed",
        bid_price=Decimal(bid),
        bid_size=bid_size,
        ask_price=Decimal(ask),
        ask_size=ask_size,
    )


def test_paper_broker_submits_and_acknowledges_order_with_paper_id():
    broker = PaperBroker(initial_cash=Decimal("100000"), cost_schedule=make_cost_schedule())

    order = Order(
        order_id="CLIENT:ORD:001",
        strategy="TEST_STRAT",
        instrument="NSE:TCS",
        side=Side.BUY,
        quantity=10,
        submitted_at=T0,
        order_type=OrderType.MARKET,
    )

    paper_order = broker.submit_order(order, submission_time=T0)
    assert paper_order.paper_order_id.startswith("PAPER:")
    assert paper_order.status == "ACKNOWLEDGED"
    assert paper_order.paper_order_id in broker.open_orders


def test_paper_broker_executes_market_buy_against_incoming_ask_quote():
    broker = PaperBroker(
        initial_cash=Decimal("100000"),
        cost_schedule=make_cost_schedule(),
        execution_latency_ms=10,
    )

    order = Order(
        order_id="ORD:002",
        strategy="TEST_STRAT",
        instrument="NSE:TCS",
        side=Side.BUY,
        quantity=10,
        submitted_at=T0,
        order_type=OrderType.MARKET,
    )
    p_ord = broker.submit_order(order, submission_time=T0)

    # Quote arrives after latency -> fill executed against ask price (100.10)
    quote = make_quote(bid="100.00", ask="100.10", lag=15)
    fills = broker.on_market_event(quote)

    assert len(fills) == 1
    fill = fills[0]
    assert fill.paper_order_id == p_ord.paper_order_id
    assert fill.quantity == 10
    assert fill.fill_price == Decimal("100.10")
    assert fill.side == Side.BUY

    # Check broker portfolio state
    assert broker.get_position("NSE:TCS") == 10
    notional = Decimal("10") * Decimal("100.10")  # 1001.00
    fee = Decimal("0.50")  # 5 bps on 1001.00 rounded to 0.01
    assert broker.cash == Decimal("100000") - notional - fee
    assert p_ord.paper_order_id not in broker.open_orders


def test_paper_broker_enforces_cash_limits_and_rejects_unfunded_buy():
    # Only 500 cash available, trying to buy 1000 worth
    broker = PaperBroker(initial_cash=Decimal("500"), cost_schedule=make_cost_schedule())

    order = Order(
        order_id="ORD:UNFUNDED",
        strategy="TEST_STRAT",
        instrument="NSE:TCS",
        side=Side.BUY,
        quantity=10,
        submitted_at=T0,
        order_type=OrderType.MARKET,
    )
    broker.submit_order(order, submission_time=T0)

    quote = make_quote(bid="100.00", ask="100.10")
    fills = broker.on_market_event(quote)

    assert len(fills) == 0  # Cannot fill
    p_ord = broker.order_history[-1]
    assert p_ord.status == "REJECTED"
    assert "insufficient cash" in p_ord.rejection_reason.lower()


def test_paper_broker_partial_fills_and_limit_order_crossing():
    broker = PaperBroker(initial_cash=Decimal("50000"), cost_schedule=make_cost_schedule())

    # Limit Buy at 99.50 (current market ask is 100.10 -> should NOT fill)
    limit_order = Order(
        order_id="ORD:LIMIT",
        strategy="TEST_STRAT",
        instrument="NSE:TCS",
        side=Side.BUY,
        quantity=20,
        submitted_at=T0,
        order_type=OrderType.LIMIT,
        limit_price=99.50,
    )
    p_ord = broker.submit_order(limit_order, submission_time=T0)

    quote1 = make_quote(bid="100.00", ask="100.10")
    fills1 = broker.on_market_event(quote1)
    assert len(fills1) == 0  # Market too high
    assert p_ord.paper_order_id in broker.open_orders

    # Next quote: ask drops to 99.40 (below limit 99.50 -> fills!)
    quote2 = QuoteEvent(
        instrument="NSE:TCS",
        event_ts=T0 + timedelta(seconds=2),
        received_ts=T0 + timedelta(seconds=2, milliseconds=10),
        sequence_number=2,
        source="paper_feed",
        bid_price=Decimal("99.30"),
        bid_size=10,  # Available depth is only 10 -> partial fill of 10!
        ask_price=Decimal("99.40"),
        ask_size=10,
    )
    fills2 = broker.on_market_event(quote2)
    assert len(fills2) == 1
    assert fills2[0].quantity == 10
    assert broker.get_position("NSE:TCS") == 10
    assert p_ord.status == "PARTIALLY_FILLED"
    assert p_ord.remaining_quantity == 10
