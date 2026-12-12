"""Regression tests reproducing all six Phase 6 audit defects."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from quantum.execution.costs import CostSchedule
from quantum.execution.models import Order, OrderType, Side
from quantum.paper.broker.broker import PaperBroker
from quantum.paper.engine import PaperTradingEngine
from quantum.paper.feed.live_connector import KiteMarketDataConnector
from quantum.paper.feed.models import QuoteEvent
from quantum.paper.feed.quality import FeedQualityMonitor, FeedStatus
from quantum.paper.reconciliation.engine import PaperReconciliationEngine
from quantum.risk.engine import RiskLimits

T0 = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def make_cost_schedule():
    return CostSchedule(
        version="v1",
        effective_from=datetime(2025, 1, 1).date(),
        effective_to=datetime(2030, 1, 1).date(),
        source="test",
        synthetic=True,
        brokerage_bps=Decimal("5"),
    )


def test_repro_kite_connector_duplicate_sequence_numbers():
    """KiteMarketDataConnector must assign distinct sequential numbers or channels to quote and trade."""
    connector = KiteMarketDataConnector(api_key="k", access_token="t", token_map={1: "NSE:INFY"})
    tick = {
        "instrument_token": 1,
        "last_price": 1500.5,
        "last_traded_quantity": 10,
        "depth": {
            "buy": [{"quantity": 100, "price": 1500.0}],
            "sell": [{"quantity": 100, "price": 1500.5}],
        },
        "timestamp": datetime(2026, 1, 1, 9, 15, 0),
    }
    events = connector.parse_tick(tick, receive_time=T0)
    assert len(events) == 2

    # Sequential processing by quality monitor must NOT trigger sequence gap
    monitor = FeedQualityMonitor()
    alert1 = monitor.observe(events[0])
    alert2 = monitor.observe(events[1])

    assert alert1 is None
    assert alert2 is None
    assert monitor.status == FeedStatus.CONNECTED


def test_repro_reconciliation_verifies_nav_and_pnl_identity():
    """Tampering with realized_pnl must be caught by reconciliation engine."""
    broker = PaperBroker(Decimal("100000"), make_cost_schedule())
    recon = PaperReconciliationEngine()

    broker.realized_pnl = Decimal("9999999")  # Arbitrary corruption
    report = recon.reconcile(broker, current_prices={"NSE:INFY": Decimal("1500.0")})

    assert report.is_reconciled is False
    assert any(
        "p&l" in d.lower() or "nav" in d.lower() or "realized" in d.lower()
        for d in report.discrepancies
    )


def test_repro_reconciliation_checks_filled_order_conservation():
    """An order marked FILLED with filled_quantity < order.quantity must trigger a discrepancy."""
    broker = PaperBroker(Decimal("100000"), make_cost_schedule())
    recon = PaperReconciliationEngine()

    order = Order(
        order_id="ORD1",
        strategy="S",
        instrument="NSE:INFY",
        side=Side.BUY,
        quantity=100,
        submitted_at=T0,
        order_type=OrderType.MARKET,
    )
    p_ord = broker.submit_order(order, T0)
    # Simulate a fill for 40 shares
    from quantum.paper.broker.orders import PaperFill

    fill = PaperFill(
        fill_id="FILL:PAPER:000001",
        paper_order_id=p_ord.paper_order_id,
        instrument="NSE:INFY",
        side=Side.BUY,
        quantity=40,
        fill_price=Decimal("1500"),
        reference_price=Decimal("1500"),
        slippage=Decimal("0"),
        fee=Decimal("3"),
        fill_ts=T0,
    )
    broker.fills.append(fill)
    broker.positions["NSE:INFY"] = 40
    broker.cash -= Decimal("60003")
    broker.total_fees += Decimal("3")
    p_ord.filled_quantity = 40
    p_ord.remaining_quantity = 0
    p_ord.status = "FILLED"  # Order for 100 shares erroneously marked FILLED at 40 shares!

    report = recon.reconcile(broker)
    assert report.is_reconciled is False
    assert any(
        "conservation" in d.lower() or "filled_quantity" in d.lower() for d in report.discrepancies
    )


def test_repro_crossed_book_does_not_execute_orders():
    """Crossed book quotes must be rejected from matching in PaperTradingEngine."""
    engine = PaperTradingEngine(
        Decimal("100000"),
        make_cost_schedule(),
        RiskLimits(max_order_quantity=1000, max_order_notional=100000.0),
    )
    q1 = QuoteEvent(
        instrument="NSE:INFY",
        event_ts=T0,
        received_ts=T0 + timedelta(milliseconds=5),
        sequence_number=1,
        source="m",
        bid_price=Decimal("100"),
        bid_size=100,
        ask_price=Decimal("101"),
        ask_size=100,
    )
    engine.process_event(q1)

    order = Order(
        order_id="ORD_L",
        strategy="S",
        instrument="NSE:INFY",
        side=Side.BUY,
        quantity=10,
        submitted_at=T0,
        order_type=OrderType.LIMIT,
        limit_price=105.0,
    )
    engine.submit_order(order)

    # Crossed quote: bid 110 >= ask 90
    q_crossed = QuoteEvent(
        instrument="NSE:INFY",
        event_ts=T0 + timedelta(seconds=1),
        received_ts=T0 + timedelta(seconds=1, milliseconds=5),
        sequence_number=2,
        source="m",
        bid_price=Decimal("110"),
        bid_size=100,
        ask_price=Decimal("90"),
        ask_size=100,
    )
    fills = engine.process_event(q_crossed)

    assert engine._strategy_suspended is True
    assert len(fills) == 0  # Must NOT execute against crossed book!


def test_repro_negative_cash_prevented_on_fee_heavy_sell():
    """A sell order where fees exceed cash + proceeds must be rejected to prevent negative cash."""

    class HighFeeSchedule(CostSchedule):
        def charges(self, quantity, price, side, when):
            return {
                "total": Decimal("25.00"),
                "brokerage": Decimal("20.00"),
                "exchange": Decimal("5.00"),
            }

    cs = HighFeeSchedule(
        version="v",
        effective_from=datetime(2025, 1, 1).date(),
        effective_to=datetime(2030, 1, 1).date(),
        source="t",
        synthetic=True,
    )
    broker = PaperBroker(Decimal("10"), cs)
    broker.positions["NSE:PENNY"] = 1
    broker.cost_basis["NSE:PENNY"] = Decimal("1")

    o_sell = Order(
        order_id="ORD_S",
        strategy="S",
        instrument="NSE:PENNY",
        side=Side.SELL,
        quantity=1,
        submitted_at=T0,
        order_type=OrderType.MARKET,
    )
    broker.submit_order(o_sell, T0)

    q_penny = QuoteEvent(
        instrument="NSE:PENNY",
        event_ts=T0,
        received_ts=T0 + timedelta(milliseconds=10),
        sequence_number=1,
        source="m",
        bid_price=Decimal("0.05"),
        bid_size=100,
        ask_price=Decimal("0.06"),
        ask_size=100,
    )
    fills = broker.on_market_event(q_penny)

    assert len(fills) == 0  # Rejects fill
    assert broker.cash >= Decimal("0")  # Cash remains non-negative


def test_repro_pre_trade_risk_enforces_max_position_weight_and_gross_exposure():
    """Engine submit_order must enforce max_position_weight and max_gross_exposure."""
    engine = PaperTradingEngine(
        Decimal("100000"),
        make_cost_schedule(),
        RiskLimits(max_order_quantity=1000, max_order_notional=100000.0, max_position_weight=0.25),
    )
    q = QuoteEvent(
        instrument="NSE:INFY",
        event_ts=T0,
        received_ts=T0 + timedelta(milliseconds=5),
        sequence_number=1,
        source="m",
        bid_price=Decimal("100"),
        bid_size=1000,
        ask_price=Decimal("101"),
        ask_size=1000,
    )
    engine.process_event(q)

    # 800 shares @ ~100 = 80,000 INR (80% of 100,000 NAV, exceeds 25% limit)
    order = Order(
        order_id="ORD1",
        strategy="S",
        instrument="NSE:INFY",
        side=Side.BUY,
        quantity=800,
        submitted_at=q.received_ts,
        order_type=OrderType.MARKET,
    )
    with pytest.raises(ValueError, match="position limit|position weight|Risk limit"):
        engine.submit_order(order)
