"""Clock quality, timestamp causality, and latency invariant tests for Phase 8."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from quantum.paper.feed.live_connector import KiteMarketDataConnector
from quantum.paper.feed.models import FeedStatus, QuoteEvent
from quantum.paper.feed.quality import FeedQualityMonitor


def test_clock_quality_preserves_authentic_receive_time_and_detects_skew():
    """Authentic local receive time must never be clamped; skew must be accurately detected by monitor."""
    connector = KiteMarketDataConnector(
        api_key="mock",
        access_token="tok",
        token_map={256265: "NSE:INFY"},
    )
    # Exchange time in IST: 2026-01-01 15:30:00 IST (10:00:00 UTC)
    exchange_dt_ist = datetime(2026, 1, 1, 15, 30, 0)
    tick = {
        "instrument_token": 256265,
        "timestamp": exchange_dt_ist,
        "last_price": 1500.0,
        "last_traded_quantity": 10,
        "depth": {
            "buy": [{"price": 1499.5, "quantity": 100}],
            "sell": [{"price": 1500.5, "quantity": 100}],
        },
    }

    # Simulate local receive time earlier than exchange time (1 second slow local clock)
    lagged_local_now = datetime(2026, 1, 1, 9, 59, 59, tzinfo=UTC)
    events = connector.parse_tick(tick, receive_time=lagged_local_now)

    assert len(events) == 2  # Quote and Trade
    quote_ev = events[0]

    # Invariant: received_ts must NOT be clamped!
    assert quote_ev.received_ts == lagged_local_now
    assert quote_ev.event_ts == datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)
    assert quote_ev.clock_offset_ms == -1000.0
    assert quote_ev.monotonic_ts is not None

    # Feed quality monitor must detect the negative latency anomaly
    mon = FeedQualityMonitor(max_stale_seconds=5.0)
    alert = mon.observe(quote_ev)
    assert alert is not None
    assert alert.alert_type == "CLOCK_SKEW_NEGATIVE_LATENCY"
    assert mon.status == FeedStatus.DEGRADED
    assert mon.clock_skew_events == 1


def test_clock_quality_detects_sequence_gaps_and_degrades_status():
    """Sequence gaps must degrade feed status and raise an alert."""
    mon = FeedQualityMonitor(max_stale_seconds=5.0)
    t0 = datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC)

    ev1 = QuoteEvent(
        source="NSE",
        instrument="NSE:TCS",
        event_ts=t0,
        received_ts=t0,
        sequence_number=1,
        bid_price=Decimal("3500.00"),
        ask_price=Decimal("3501.00"),
        bid_size=10,
        ask_size=10,
    )
    mon.observe(ev1)
    assert mon.status == FeedStatus.CONNECTED

    # Inject sequence gap: seq 4 instead of expected seq 2
    ev_gap = QuoteEvent(
        source="NSE",
        instrument="NSE:TCS",
        event_ts=t0 + timedelta(seconds=1),
        received_ts=t0 + timedelta(seconds=1),
        sequence_number=4,
        bid_price=Decimal("3500.00"),
        ask_price=Decimal("3501.00"),
        bid_size=10,
        ask_size=10,
    )
    alert = mon.observe(ev_gap)
    assert alert is not None
    assert alert.alert_type == "SEQUENCE_GAP"
    assert mon.status == FeedStatus.DEGRADED
