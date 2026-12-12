"""Deterministic mock real-time market data streaming provider."""

from datetime import datetime, timedelta
from decimal import Decimal

import numpy as np

from quantum.paper.feed.models import QuoteEvent


class MockStreamingProvider:
    """Generates synthetic streaming quotes with deterministic price path and latency."""

    def __init__(
        self,
        instrument: str,
        base_price: Decimal,
        tick_size: Decimal,
        start_time: datetime,
        seed: int = 42,
        half_spread_ticks: int = 1,
        latency_ms: int = 5,
    ):
        if not instrument or not isinstance(instrument, str):
            raise ValueError("instrument must be a non-empty string")
        if base_price <= 0 or tick_size <= 0:
            raise ValueError("base_price and tick_size must be strictly positive")
        if start_time.tzinfo is None:
            raise ValueError("start_time must be timezone-aware")
        if half_spread_ticks <= 0:
            raise ValueError("half_spread_ticks must be positive")

        self.instrument = instrument
        self.current_price = base_price
        self.tick_size = tick_size
        self.current_time = start_time
        self.half_spread = tick_size * Decimal(str(half_spread_ticks))
        self.latency = timedelta(milliseconds=latency_ms)
        self.rng = np.random.default_rng(seed)
        self.seq = 0

    def generate_next_event(self) -> QuoteEvent:
        """Step the price path and yield the next streaming QuoteEvent."""
        self.seq += 1
        # Random step in tick units {-2, -1, 0, 1, 2}
        step_ticks = int(self.rng.choice([-2, -1, 0, 1, 2], p=[0.1, 0.2, 0.4, 0.2, 0.1]))
        self.current_price = max(
            self.tick_size * Decimal("10"),
            self.current_price + self.tick_size * Decimal(str(step_ticks)),
        )

        event_ts = self.current_time
        received_ts = event_ts + self.latency
        self.current_time += timedelta(seconds=1)

        bid_px = (self.current_price - self.half_spread).quantize(self.tick_size)
        ask_px = (self.current_price + self.half_spread).quantize(self.tick_size)

        return QuoteEvent(
            instrument=self.instrument,
            event_ts=event_ts,
            received_ts=received_ts,
            sequence_number=self.seq,
            source="mock_streaming",
            bid_price=bid_px,
            bid_size=int(self.rng.integers(100, 1000)),
            ask_price=ask_px,
            ask_size=int(self.rng.integers(100, 1000)),
        )
