"""Unit tests for independent paper trading reconciliation and mandatory risk integration."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from quantum.execution.costs import CostSchedule
from quantum.execution.models import Order, OrderType, Side
from quantum.paper.broker.broker import PaperBroker
from quantum.paper.feed.models import QuoteEvent
from quantum.paper.reconciliation.engine import PaperReconciliationEngine

T0 = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def make_cost_schedule():
    return CostSchedule(
        version="v1_paper",
        effective_from=datetime(2025, 1, 1).date(),
        effective_to=datetime(2030, 1, 1).date(),
        source="test_costs",
        synthetic=True,
        brokerage_bps=Decimal("10"),
    )


def test_reconciliation_engine_verifies_valid_order_and_cash_ledger():
    broker = PaperBroker(initial_cash=Decimal("100000"), cost_schedule=make_cost_schedule())
    reconciler = PaperReconciliationEngine()

    # Submit and fill a buy order
    order = Order(
        order_id="ORD:001",
        strategy="RECON_STRAT",
        instrument="NSE:INFY",
        side=Side.BUY,
        quantity=50,
        submitted_at=T0,
        order_type=OrderType.MARKET,
    )
    broker.submit_order(order, submission_time=T0)
    quote = QuoteEvent(
        instrument="NSE:INFY",
        event_ts=T0 + timedelta(seconds=1),
        received_ts=T0 + timedelta(seconds=1, milliseconds=10),
        sequence_number=1,
        source="feed",
        bid_price=Decimal("1500.00"),
        bid_size=100,
        ask_price=Decimal("1500.50"),
        ask_size=100,
    )
    broker.on_market_event(quote)

    # Reconcile
    current_prices = {"NSE:INFY": Decimal("1500.50")}
    report = reconciler.reconcile(broker, current_prices=current_prices)

    assert report.is_reconciled is True
    assert report.discrepancy_count == 0
    assert report.total_orders_verified == 1
    assert report.total_fills_verified == 1
    assert report.position_discrepancies == {}
    assert report.cash_discrepancy == Decimal("0.00")


def test_reconciliation_engine_flags_tampered_cash_or_position():
    broker = PaperBroker(initial_cash=Decimal("100000"), cost_schedule=make_cost_schedule())
    reconciler = PaperReconciliationEngine()

    order = Order(
        order_id="ORD:002",
        strategy="RECON_STRAT",
        instrument="NSE:INFY",
        side=Side.BUY,
        quantity=10,
        submitted_at=T0,
        order_type=OrderType.MARKET,
    )
    broker.submit_order(order, submission_time=T0)
    quote = QuoteEvent(
        instrument="NSE:INFY",
        event_ts=T0 + timedelta(seconds=1),
        received_ts=T0 + timedelta(seconds=1, milliseconds=10),
        sequence_number=1,
        source="feed",
        bid_price=Decimal("1500.00"),
        bid_size=100,
        ask_price=Decimal("1500.50"),
        ask_size=100,
    )
    broker.on_market_event(quote)

    # Simulate an external corruption/tampering of cash
    broker.cash -= Decimal("100.00")

    current_prices = {"NSE:INFY": Decimal("1500.50")}
    report = reconciler.reconcile(broker, current_prices=current_prices)

    assert report.is_reconciled is False
    assert report.discrepancy_count > 0
    assert report.cash_discrepancy != Decimal("0.00")
    assert "cash ledger discrepancy" in report.discrepancies[0].lower()
