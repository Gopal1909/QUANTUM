"""Market data feed quality monitor and anomaly detector."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from quantum.paper.feed.models import FeedStatus, MarketEvent, QuoteEvent


@dataclass(frozen=True)
class FeedAlert:
    alert_type: str
    timestamp: datetime
    message: str
    expected_sequence: int | None = None
    observed_sequence: int | None = None


class FeedQualityMonitor:
    """Monitors incoming streaming market data for sequence continuity, staleness, and book anomalies."""

    def __init__(self, max_stale_seconds: float = 5.0):
        if max_stale_seconds <= 0:
            raise ValueError("max_stale_seconds must be positive")
        self.max_stale = timedelta(seconds=max_stale_seconds)
        self.status = FeedStatus.DISCONNECTED
        self.last_event_ts: datetime | None = None
        self.last_received_ts: datetime | None = None
        self.expected_seq: int | None = None
        self.expected_seqs: dict[str, int] = {}
        self.alerts: list[FeedAlert] = []
        self._message_count = 0
        self.clock_skew_events = 0

    @property
    def message_count(self) -> int:
        return self._message_count

    def observe(self, event: MarketEvent) -> FeedAlert | None:
        """Process incoming market event and check quality invariants."""
        if not isinstance(event, MarketEvent):
            raise ValueError("event must be a MarketEvent")

        self._message_count += 1
        now = event.received_ts
        channel_key = f"{event.source}:{event.instrument}"

        # 0. Check clock skew (negative latency anomaly)
        offset_ms = (
            event.clock_offset_ms
            if event.clock_offset_ms is not None
            else (event.received_ts - event.event_ts).total_seconds() * 1000.0
        )
        if offset_ms < 0:
            alert = FeedAlert(
                alert_type="CLOCK_SKEW_NEGATIVE_LATENCY",
                timestamp=now,
                message=f"Negative latency detected on {channel_key}: clock offset {offset_ms:.2f}ms",
            )
            self.alerts.append(alert)
            self.status = FeedStatus.DEGRADED
            self.clock_skew_events += 1
            self.expected_seqs[channel_key] = event.sequence_number + 1
            self.expected_seq = event.sequence_number + 1
            self.last_received_ts = now
            self.last_event_ts = event.event_ts
            return alert

        # 1. Check out-of-order received time
        if self.last_received_ts is not None and now < self.last_received_ts:
            alert = FeedAlert(
                alert_type="OUT_OF_ORDER_RECEIPT",
                timestamp=now,
                message=f"Received timestamp {now} is earlier than previous {self.last_received_ts}",
            )
            self.alerts.append(alert)
            self.status = FeedStatus.DEGRADED
            return alert

        # 2. Check sequence gaps per channel
        expected = self.expected_seqs.get(channel_key)
        if expected is not None and event.sequence_number != expected:
            alert = FeedAlert(
                alert_type="SEQUENCE_GAP",
                timestamp=now,
                message=f"Sequence gap detected on {channel_key}: expected {expected}, observed {event.sequence_number}",
                expected_sequence=expected,
                observed_sequence=event.sequence_number,
            )
            self.alerts.append(alert)
            self.status = FeedStatus.DEGRADED
            self.expected_seqs[channel_key] = event.sequence_number + 1
            self.expected_seq = event.sequence_number + 1
            self.last_received_ts = now
            self.last_event_ts = event.event_ts
            return alert

        # 3. Check crossed book anomaly on quote
        if isinstance(event, QuoteEvent) and event.is_crossed:
            alert = FeedAlert(
                alert_type="CROSSED_BOOK",
                timestamp=now,
                message=f"Crossed book on {event.instrument}: bid {event.bid_price} >= ask {event.ask_price}",
            )
            self.alerts.append(alert)
            self.status = FeedStatus.DEGRADED
            self.expected_seqs[channel_key] = event.sequence_number + 1
            self.expected_seq = event.sequence_number + 1
            self.last_received_ts = now
            self.last_event_ts = event.event_ts
            return alert

        # Clean event: update state
        self.last_event_ts = event.event_ts
        self.last_received_ts = now
        self.expected_seqs[channel_key] = event.sequence_number + 1
        self.expected_seq = event.sequence_number + 1
        self.status = FeedStatus.CONNECTED
        return None

    def check_staleness(self, as_of: datetime) -> FeedStatus:
        """Evaluate if the feed has exceeded the maximum silence threshold."""
        if as_of.tzinfo is None:
            raise ValueError("as_of must be timezone-aware")
        if self.last_received_ts is None:
            return FeedStatus.DISCONNECTED
        if as_of - self.last_received_ts > self.max_stale:
            self.status = FeedStatus.STALE
            return FeedStatus.STALE
        return self.status

    def is_healthy(self, as_of: datetime) -> bool:
        """Returns True if the feed is currently connected and not stale."""
        current_status = self.check_staleness(as_of)
        return current_status == FeedStatus.CONNECTED
