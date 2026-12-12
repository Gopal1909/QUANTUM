"""Unit tests for paper trading market data feed models and quality monitoring."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from quantum.paper.feed.models import FeedStatus, QuoteEvent
from quantum.paper.feed.quality import FeedQualityMonitor

T0 = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def make_quote(seq=1, lag=10, bid="99.95", ask="100.05", bid_size=100, ask_size=100):
    return QuoteEvent(
        instrument="NSE:RELIANCE",
        bid_price=Decimal(bid),
        bid_size=bid_size,
        ask_price=Decimal(ask),
        ask_size=ask_size,
        event_ts=T0 + timedelta(milliseconds=seq * 100),
        received_ts=T0 + timedelta(milliseconds=seq * 100 + lag),
        sequence_number=seq,
        source="mock_feed",
    )


def test_quote_event_enforces_causality_and_valid_prices():
    # Valid quote
    q = make_quote(seq=1)
    assert q.mid_price == Decimal("100.00")
    assert q.spread == Decimal("0.10")

    # Negative price rejected
    with pytest.raises(ValueError, match="prices must be strictly positive"):
        make_quote(bid="-10.0")

    # Negative latency rejected (future leakage)
    with pytest.raises(ValueError, match="received_ts must be >= event_ts"):
        QuoteEvent(
            instrument="NSE:RELIANCE",
            bid_price=Decimal("99.95"),
            bid_size=100,
            ask_price=Decimal("100.05"),
            ask_size=100,
            event_ts=T0 + timedelta(seconds=5),
            received_ts=T0 + timedelta(seconds=4),  # received before event occurred
            sequence_number=1,
            source="mock_feed",
        )


def test_feed_quality_monitor_detects_sequence_gaps():
    monitor = FeedQualityMonitor(max_stale_seconds=5.0)

    # Process seq 1
    alert = monitor.observe(make_quote(seq=1))
    assert alert is None
    assert monitor.status == FeedStatus.CONNECTED

    # Jump to seq 5 (sequence gap!)
    alert = monitor.observe(make_quote(seq=5))
    assert alert is not None
    assert alert.alert_type == "SEQUENCE_GAP"
    assert alert.expected_sequence == 2
    assert alert.observed_sequence == 5
    assert monitor.status == FeedStatus.DEGRADED


def test_feed_quality_monitor_detects_stale_feed():
    monitor = FeedQualityMonitor(max_stale_seconds=2.0)

    # Observe tick at t=0
    monitor.observe(make_quote(seq=1))
    assert monitor.is_healthy(as_of=T0 + timedelta(seconds=1)) is True

    # Check at t=3 seconds (exceeds 2.0s stale limit)
    assert monitor.is_healthy(as_of=T0 + timedelta(seconds=3)) is False
    assert monitor.check_staleness(as_of=T0 + timedelta(seconds=3)) == FeedStatus.STALE


def test_feed_quality_monitor_detects_crossed_book():
    monitor = FeedQualityMonitor(max_stale_seconds=5.0)
    # Crossed book: bid 101 >= ask 100
    crossed_quote = make_quote(seq=1, bid="101.00", ask="100.00")
    alert = monitor.observe(crossed_quote)
    assert alert is not None
    assert alert.alert_type == "CROSSED_BOOK"
    assert monitor.is_healthy(as_of=crossed_quote.received_ts) is False
