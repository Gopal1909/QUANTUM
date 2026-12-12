"""Reliability and failure engineering regression tests for Phase 8."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from quantum.execution.costs import CostSchedule
from quantum.execution.models import Order, OrderType, Side
from quantum.paper.engine import PaperTradingEngine
from quantum.paper.feed.mock import MockStreamingProvider
from quantum.paper.feed.models import QuoteEvent
from quantum.paper.feed.replay import ReplayFeedConnector
from quantum.paper.recorder.recorder import MarketEventRecorder
from quantum.risk.engine import RiskLimits


def make_cost_schedule() -> CostSchedule:
    return CostSchedule(
        version="v1_rel",
        effective_from=datetime(2025, 1, 1).date(),
        effective_to=datetime(2030, 1, 1).date(),
        source="synthetic_schedule",
        synthetic=True,
        brokerage_bps=Decimal("5"),
        exchange_bps=Decimal("3"),
        gst_rate=Decimal("0.18"),
    )


def test_reliability_fault_injection_crossed_book_halts_and_rejects_matching(tmp_path):
    """Crossed books must halt trading and reject order matching."""
    tape = tmp_path / "tape.jsonl"
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)

    with PaperTradingEngine(
        initial_cash=Decimal("100000"),
        cost_schedule=make_cost_schedule(),
        risk_limits=RiskLimits(max_order_quantity=100, max_order_notional=50000.0),
        recorder_path=tape,
        execution_latency_ms=5,
    ) as engine:
        # Clean quote
        clean_q = QuoteEvent(
            source="NSE",
            instrument="NSE:TCS",
            event_ts=t0,
            received_ts=t0,
            sequence_number=1,
            bid_price=Decimal("3500.00"),
            ask_price=Decimal("3501.00"),
            bid_size=100,
            ask_size=100,
        )
        engine.process_event(clean_q)
        assert engine.latest_prices["NSE:TCS"] == Decimal("3500.50")

        # Submit valid order
        ord1 = Order(
            order_id="ORD:001",
            strategy="RELIABILITY_TEST",
            instrument="NSE:TCS",
            side=Side.BUY,
            quantity=5,
            submitted_at=t0,
            order_type=OrderType.MARKET,
        )
        engine.submit_order(ord1)

        # Fault injection: Crossed book quote arrives
        crossed_q = QuoteEvent(
            source="NSE",
            instrument="NSE:TCS",
            event_ts=t0 + timedelta(seconds=1),
            received_ts=t0 + timedelta(seconds=1),
            sequence_number=2,
            bid_price=Decimal("3510.00"),
            ask_price=Decimal("3500.00"),  # crossed: bid >= ask
            bid_size=100,
            ask_size=100,
        )
        fills = engine.process_event(crossed_q)

        # Crossed book must be rejected: zero fills executed, price cache untouched
        assert len(fills) == 0
        assert engine.latest_prices["NSE:TCS"] == Decimal("3500.50")
        crossed_alerts = [a for a in engine.monitor.alerts if a.alert_type == "CROSSED_BOOK"]
        assert len(crossed_alerts) >= 1


def test_reliability_crash_recovery_and_tape_replay(tmp_path):
    """Audit tape recorded during execution must be 100% replayable deterministically."""
    tape_path = tmp_path / "crash_tape.jsonl"
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)

    # Session 1: Produce and record events
    with MarketEventRecorder(tape_path) as recorder:
        provider = MockStreamingProvider(
            "NSE:INFY", Decimal("1500.00"), Decimal("0.05"), t0, seed=42
        )
        recorded_events = [provider.generate_next_event() for _ in range(10)]
        for ev in recorded_events:
            recorder.record(ev)

    # Session 2: Crash recovery & replay from disk tape
    replayer = ReplayFeedConnector.from_file(tape_path)
    replayed = list(replayer.stream())

    assert len(replayed) == 10
    for orig, rep in zip(recorded_events, replayed, strict=True):
        assert orig.source == rep.source
        assert orig.instrument == rep.instrument
        assert orig.sequence_number == rep.sequence_number
        assert orig.event_ts == rep.event_ts
        assert orig.received_ts == rep.received_ts


def test_reliability_kill_switch_permanently_blocks_new_orders(tmp_path):
    """Emergency kill switch must immediately halt engine and reject subsequent orders."""
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)
    with PaperTradingEngine(
        initial_cash=Decimal("100000"),
        cost_schedule=make_cost_schedule(),
        risk_limits=RiskLimits(max_order_quantity=100, max_order_notional=50000.0),
    ) as engine:
        engine.latest_prices["NSE:TCS"] = Decimal("3500.00")
        # Trigger emergency kill switch
        engine.trigger_kill_switch("Simulated loss circuit breaker", when=t0)
        assert engine._strategy_suspended is True

        # Attempt to submit new order must raise ValueError
        ord_blocked = Order(
            order_id="ORD:BLOCKED",
            strategy="TEST",
            instrument="NSE:TCS",
            side=Side.BUY,
            quantity=5,
            submitted_at=t0,
            order_type=OrderType.MARKET,
        )
        with pytest.raises(ValueError, match="Trading suspended due to feed conditions"):
            engine.submit_order(ord_blocked)
