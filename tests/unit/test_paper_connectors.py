"""Unit tests for replay and mock streaming market data connectors."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from quantum.paper.feed.mock import MockStreamingProvider
from quantum.paper.feed.models import QuoteEvent
from quantum.paper.feed.replay import ReplayFeedConnector

T0 = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def test_replay_feed_connector_replays_events_in_chronological_order():
    events = [
        QuoteEvent(
            instrument="NSE:TCS",
            event_ts=T0,
            received_ts=T0 + timedelta(milliseconds=5),
            sequence_number=1,
            source="replay",
            bid_price=Decimal("3500.00"),
            bid_size=100,
            ask_price=Decimal("3500.50"),
            ask_size=200,
        ),
        QuoteEvent(
            instrument="NSE:TCS",
            event_ts=T0 + timedelta(seconds=1),
            received_ts=T0 + timedelta(seconds=1, milliseconds=5),
            sequence_number=2,
            source="replay",
            bid_price=Decimal("3500.25"),
            bid_size=150,
            ask_price=Decimal("3500.75"),
            ask_size=250,
        ),
    ]
    connector = ReplayFeedConnector(events)
    replayed = list(connector.stream())

    assert len(replayed) == 2
    assert replayed[0].sequence_number == 1
    assert replayed[1].sequence_number == 2
    assert replayed[0].event_ts < replayed[1].event_ts


def test_mock_streaming_provider_generates_deterministic_stream():
    provider = MockStreamingProvider(
        instrument="NSE:INFY",
        base_price=Decimal("1500.00"),
        tick_size=Decimal("0.05"),
        start_time=T0,
        seed=42,
    )
    stream_1 = [provider.generate_next_event() for _ in range(5)]

    # Re-instantiate with identical seed
    provider_2 = MockStreamingProvider(
        instrument="NSE:INFY",
        base_price=Decimal("1500.00"),
        tick_size=Decimal("0.05"),
        start_time=T0,
        seed=42,
    )
    stream_2 = [provider_2.generate_next_event() for _ in range(5)]

    assert [e.bid_price for e in stream_1] == [e.bid_price for e in stream_2]
    assert [e.sequence_number for e in stream_1] == [1, 2, 3, 4, 5]
