"""Market data streaming event models with strict timestamp and price causality."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum


class FeedStatus(StrEnum):
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"
    DEGRADED = "DEGRADED"
    STALE = "STALE"


@dataclass(frozen=True, kw_only=True)
class MarketEvent:
    instrument: str
    event_ts: datetime
    received_ts: datetime
    sequence_number: int
    source: str
    monotonic_ts: float | None = None
    clock_offset_ms: float | None = None
    clock_uncertainty_ms: float = 0.0
    allow_clock_skew: bool = False

    def __post_init__(self):
        if not self.instrument or not isinstance(self.instrument, str):
            raise ValueError("instrument must be a non-empty string")
        if self.event_ts.tzinfo is None or self.received_ts.tzinfo is None:
            raise ValueError("event_ts and received_ts must be timezone-aware")
        if self.clock_offset_ms is None:
            offset = (self.received_ts - self.event_ts).total_seconds() * 1000.0
            object.__setattr__(self, "clock_offset_ms", offset)
        if self.received_ts < self.event_ts and not self.allow_clock_skew:
            raise ValueError(
                "Causality violation: received_ts must be >= event_ts; pass allow_clock_skew=True to preserve raw feed clock skew"
            )
        if self.sequence_number < 0:
            raise ValueError("sequence_number must be non-negative")


@dataclass(frozen=True, kw_only=True)
class QuoteEvent(MarketEvent):
    bid_price: Decimal
    bid_size: int
    ask_price: Decimal
    ask_size: int

    def __post_init__(self):
        super().__post_init__()
        if not isinstance(self.bid_price, Decimal) or not isinstance(self.ask_price, Decimal):
            raise ValueError("bid_price and ask_price must be Decimals")
        if self.bid_price <= 0 or self.ask_price <= 0:
            raise ValueError("bid_price and ask_price prices must be strictly positive")
        if self.bid_size <= 0 or self.ask_size <= 0:
            raise ValueError("bid_size and ask_size must be strictly positive integers")

    @property
    def mid_price(self) -> Decimal:
        return (self.bid_price + self.ask_price) / Decimal("2")

    @property
    def spread(self) -> Decimal:
        return self.ask_price - self.bid_price

    @property
    def is_crossed(self) -> bool:
        return self.bid_price >= self.ask_price


@dataclass(frozen=True, kw_only=True)
class TradeEvent(MarketEvent):
    price: Decimal
    quantity: int
    aggressor_side: str = "UNKNOWN"

    def __post_init__(self):
        super().__post_init__()
        if not isinstance(self.price, Decimal) or self.price <= 0:
            raise ValueError("trade price must be a strictly positive Decimal")
        if self.quantity <= 0:
            raise ValueError("trade quantity must be positive")


@dataclass(frozen=True, kw_only=True)
class BarEvent(MarketEvent):
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal

    def __post_init__(self):
        super().__post_init__()
        if not (self.low <= self.open <= self.high and self.low <= self.close <= self.high):
            raise ValueError("bar prices must satisfy low <= open/close <= high")
        if self.low <= 0 or self.volume < 0:
            raise ValueError("prices must be positive and volume non-negative")
