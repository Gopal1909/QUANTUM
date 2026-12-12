"""Historical event-tape and data replay connector for paper trading."""

import json
from collections.abc import Iterator, Sequence
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from quantum.paper.feed.models import BarEvent, MarketEvent, QuoteEvent, TradeEvent


class ReplayFeedConnector:
    """Streams historical market events in strict chronological order."""

    def __init__(self, events: Sequence[MarketEvent]):
        if not events:
            raise ValueError("events sequence cannot be empty")
        # Validate that events are strictly sorted by received_ts
        for i in range(1, len(events)):
            if events[i].received_ts < events[i - 1].received_ts:
                raise ValueError("events must be strictly sorted by received_ts")
        self._events = tuple(events)

    @classmethod
    def from_file(cls, path: Path | str) -> "ReplayFeedConnector":
        """Load and parse events from an append-only JSONL tape."""
        p = Path(path).resolve()
        if not p.exists():
            raise FileNotFoundError(f"Tape file not found: {p}")

        events: list[MarketEvent] = []
        with open(p, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                d = json.loads(line)
                ev_type = d.get("type")
                ev_ts = datetime.fromisoformat(d["event_ts"])
                rec_ts = datetime.fromisoformat(d["received_ts"])

                if ev_type == "QuoteEvent":
                    events.append(
                        QuoteEvent(
                            source=d["source"],
                            instrument=d["instrument"],
                            event_ts=ev_ts,
                            received_ts=rec_ts,
                            sequence_number=d["sequence_number"],
                            bid_price=Decimal(d["bid_price"]),
                            ask_price=Decimal(d["ask_price"]),
                            bid_size=d["bid_size"],
                            ask_size=d["ask_size"],
                        )
                    )
                elif ev_type == "TradeEvent":
                    events.append(
                        TradeEvent(
                            source=d["source"],
                            instrument=d["instrument"],
                            event_ts=ev_ts,
                            received_ts=rec_ts,
                            sequence_number=d["sequence_number"],
                            price=Decimal(d["price"]),
                            quantity=d["quantity"],
                            aggressor_side=d.get("aggressor_side"),
                        )
                    )
                elif ev_type == "BarEvent":
                    events.append(
                        BarEvent(
                            source=d["source"],
                            instrument=d["instrument"],
                            event_ts=ev_ts,
                            received_ts=rec_ts,
                            sequence_number=d["sequence_number"],
                            open=Decimal(d["open"]),
                            high=Decimal(d["high"]),
                            low=Decimal(d["low"]),
                            close=Decimal(d["close"]),
                            volume=Decimal(str(d["volume"])),
                        )
                    )

        return cls(events)

    def stream(self) -> Iterator[MarketEvent]:
        """Yield events sequentially."""
        yield from self._events
