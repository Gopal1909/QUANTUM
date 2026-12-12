"""Auditable market event recorder and replay stream."""

import hashlib
import json
from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from quantum.paper.feed.models import BarEvent, MarketEvent, QuoteEvent, TradeEvent


class MarketEventRecorder:
    """Records streaming market events to append-only JSONL with SHA-256 integrity hash."""

    def __init__(self, filepath: Path):
        self.filepath = Path(filepath).resolve()
        self.filepath.parent.mkdir(parents=True, exist_ok=True)
        self._file = open(self.filepath, "w", encoding="utf-8")
        self._hasher = hashlib.sha256()
        self.event_count = 0

    def record(self, event: MarketEvent) -> None:
        """Serialize and append event to disk."""
        data = {
            "type": event.__class__.__name__,
            "instrument": event.instrument,
            "event_ts": event.event_ts.isoformat(),
            "received_ts": event.received_ts.isoformat(),
            "sequence_number": event.sequence_number,
            "source": event.source,
        }
        if isinstance(event, QuoteEvent):
            data.update(
                {
                    "bid_price": str(event.bid_price),
                    "bid_size": event.bid_size,
                    "ask_price": str(event.ask_price),
                    "ask_size": event.ask_size,
                }
            )
        elif isinstance(event, TradeEvent):
            data.update(
                {
                    "price": str(event.price),
                    "quantity": event.quantity,
                    "aggressor_side": event.aggressor_side,
                }
            )
        elif isinstance(event, BarEvent):
            data.update(
                {
                    "open": str(event.open),
                    "high": str(event.high),
                    "low": str(event.low),
                    "close": str(event.close),
                    "volume": str(event.volume),
                }
            )

        line = json.dumps(data) + "\n"
        self._file.write(line)
        self._file.flush()
        self._hasher.update(line.encode("utf-8"))
        self.event_count += 1

    def close(self) -> None:
        if not self._file.closed:
            self._file.close()

    def __enter__(self) -> "MarketEventRecorder":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @property
    def stream_hash(self) -> str:
        return self._hasher.hexdigest()

    def replay(self) -> Iterator[MarketEvent]:
        """Read back recorded events from disk in exact sequence."""
        self.close()
        with open(self.filepath, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                d = json.loads(line)
                ev_type = d["type"]
                event_ts = datetime.fromisoformat(d["event_ts"])
                received_ts = datetime.fromisoformat(d["received_ts"])

                if ev_type == "QuoteEvent":
                    yield QuoteEvent(
                        instrument=d["instrument"],
                        event_ts=event_ts,
                        received_ts=received_ts,
                        sequence_number=d["sequence_number"],
                        source=d["source"],
                        bid_price=Decimal(d["bid_price"]),
                        bid_size=d["bid_size"],
                        ask_price=Decimal(d["ask_price"]),
                        ask_size=d["ask_size"],
                    )
                elif ev_type == "TradeEvent":
                    yield TradeEvent(
                        instrument=d["instrument"],
                        event_ts=event_ts,
                        received_ts=received_ts,
                        sequence_number=d["sequence_number"],
                        source=d["source"],
                        price=Decimal(d["price"]),
                        quantity=d["quantity"],
                        aggressor_side=d["aggressor_side"],
                    )
                elif ev_type == "BarEvent":
                    yield BarEvent(
                        instrument=d["instrument"],
                        event_ts=event_ts,
                        received_ts=received_ts,
                        sequence_number=d["sequence_number"],
                        source=d["source"],
                        open=Decimal(d["open"]),
                        high=Decimal(d["high"]),
                        low=Decimal(d["low"]),
                        close=Decimal(d["close"]),
                        volume=Decimal(d["volume"]),
                    )
