"""Unit tests for the integrated PaperTradingEngine and MarketEventRecorder."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from quantum.execution.costs import CostSchedule
from quantum.execution.models import Order, OrderType, Side
from quantum.paper.engine import PaperTradingEngine
from quantum.paper.feed.mock import MockStreamingProvider
from quantum.paper.feed.models import QuoteEvent
from quantum.paper.recorder.recorder import MarketEventRecorder
from quantum.risk.engine import RiskLimits

T0 = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def make_cost_schedule():
    return CostSchedule(
        version="v1_paper",
        effective_from=datetime(2025, 1, 1).date(),
        effective_to=datetime(2030, 1, 1).date(),
        source="test_costs",
        synthetic=True,
        brokerage_bps=Decimal("5"),
    )


def test_market_event_recorder_records_and_replays_events(tmp_path: Path):
    tape_path = tmp_path / "events.jsonl"
    recorder = MarketEventRecorder(tape_path)

    event1 = QuoteEvent(
        instrument="NSE:SBIN",
        event_ts=T0,
        received_ts=T0 + timedelta(milliseconds=5),
        sequence_number=1,
        source="mock",
        bid_price=Decimal("600.00"),
        bid_size=100,
        ask_price=Decimal("600.20"),
        ask_size=100,
    )
    event2 = QuoteEvent(
        instrument="NSE:SBIN",
        event_ts=T0 + timedelta(seconds=1),
        received_ts=T0 + timedelta(seconds=1, milliseconds=5),
        sequence_number=2,
        source="mock",
        bid_price=Decimal("600.10"),
        bid_size=150,
        ask_price=Decimal("600.30"),
        ask_size=150,
    )

    recorder.record(event1)
    recorder.record(event2)
    recorder.close()

    assert tape_path.exists()
    assert recorder.event_count == 2
    assert len(recorder.stream_hash) == 64

    # Replay
    replayed = list(recorder.replay())
    assert len(replayed) == 2
    assert replayed[0].instrument == "NSE:SBIN"
    assert replayed[0].bid_price == Decimal("600.00")
    assert replayed[1].sequence_number == 2


def test_paper_trading_engine_runs_integrated_lifecycle_with_risk_and_reconciliation(
    tmp_path: Path,
):
    tape_path = tmp_path / "engine_tape.jsonl"
    with PaperTradingEngine(
        initial_cash=Decimal("100000"),
        cost_schedule=make_cost_schedule(),
        risk_limits=RiskLimits(
            max_order_quantity=100, max_order_notional=50000.0, max_position_weight=0.50
        ),
        recorder_path=tape_path,
        execution_latency_ms=5,
    ) as engine:
        # 1. Feed 3 quotes
        provider = MockStreamingProvider(
            instrument="NSE:TCS",
            base_price=Decimal("3500.00"),
            tick_size=Decimal("0.05"),
            start_time=T0,
            seed=42,
        )
        events = [provider.generate_next_event() for _ in range(3)]

        # Step 1: feed arrives
        engine.process_event(events[0])

        # Step 2: Submit order through engine (must pass RiskGate)
        order = Order(
            order_id="ENG:ORD:001",
            strategy="MOMENTUM_PAPER",
            instrument="NSE:TCS",
            side=Side.BUY,
            quantity=10,
            submitted_at=events[0].received_ts,
            order_type=OrderType.MARKET,
        )
        p_ord = engine.submit_order(order)
        assert p_ord is not None
        assert p_ord.status == "ACKNOWLEDGED"

        # Step 3: Next events execute order
        engine.process_event(events[1])
        engine.process_event(events[2])

        report = engine.generate_report()
        assert report["initial_cash"] == Decimal("100000")
        assert report["fills_count"] == 1
        assert report["positions"]["NSE:TCS"] == 10
        assert report["is_reconciled"] is True
        assert report["feed_healthy"] is True
        assert report["live_execution"] == "UNAVAILABLE"
