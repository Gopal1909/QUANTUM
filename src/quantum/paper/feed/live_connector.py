"""Authorized real-market-data streaming provider adapter (Zerodha Kite Connect protocol).

Parses authentic streaming market data ticks, converts exchange timestamps (Asia/Kolkata)
to UTC, enforces causality invariants, and normalizes into QuoteEvent and TradeEvent.
Live order execution is structurally UNAVAILABLE.
"""

import os
import time
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from quantum.paper.feed.models import MarketEvent, QuoteEvent, TradeEvent

MARKET_TIMEZONE = ZoneInfo("Asia/Kolkata")


class KiteMarketDataConnector:
    """Connector and parser for authorized Zerodha Kite Connect WebSocket streaming market data."""

    def __init__(
        self,
        token_map: dict[int, str],
        api_key: str | None = None,
        access_token: str | None = None,
        source_name: str = "zerodha_kite_feed",
    ):
        resolved_api_key = api_key or os.environ.get("KITE_API_KEY")
        resolved_access_token = access_token or os.environ.get("KITE_ACCESS_TOKEN")

        if not resolved_api_key or not resolved_access_token:
            raise ValueError(
                "API key and access token must be provided either via constructor "
                "or KITE_API_KEY / KITE_ACCESS_TOKEN environment variables."
            )

        if not isinstance(token_map, dict) or not token_map:
            raise ValueError(
                "token_map must be a non-empty dictionary mapping token IDs to symbols"
            )

        self.api_key = resolved_api_key
        self.access_token = resolved_access_token
        self.token_map = dict(token_map)
        self.source_name = source_name
        self._seq_counters: dict[str, int] = {}

    def __repr__(self) -> str:
        return f"<KiteMarketDataConnector source={self.source_name} api_key=[REDACTED] tokens={len(self.token_map)}>"

    def parse_tick(
        self,
        tick: dict,
        receive_time: datetime | None = None,
    ) -> list[MarketEvent]:
        """Normalize an incoming dictionary tick payload from the broker feed into MarketEvents."""
        if not isinstance(tick, dict):
            raise ValueError("tick must be a dictionary")

        token = tick.get("instrument_token")
        if token not in self.token_map:
            return []

        instrument = self.token_map[token]
        raw_ts = tick.get("timestamp")

        # 1. Normalize exchange timestamp to UTC aware
        if isinstance(raw_ts, datetime):
            if raw_ts.tzinfo is None:
                # Naive timestamps from Indian brokers are in Asia/Kolkata
                event_ts = raw_ts.replace(tzinfo=MARKET_TIMEZONE).astimezone(UTC)
            else:
                event_ts = raw_ts.astimezone(UTC)
        else:
            event_ts = datetime.now(UTC)

        received_ts = receive_time if receive_time is not None else datetime.now(UTC)
        if received_ts.tzinfo is None:
            received_ts = received_ts.replace(tzinfo=UTC)
        else:
            received_ts = received_ts.astimezone(UTC)

        receive_monotonic = time.monotonic()
        offset_ms = (received_ts - event_ts).total_seconds() * 1000.0

        events: list[MarketEvent] = []

        # 2. Extract Top of Book Quote if available
        depth = tick.get("depth", {})
        buy_depth = depth.get("buy", [])
        sell_depth = depth.get("sell", [])

        if buy_depth and sell_depth:
            top_bid = buy_depth[0]
            top_ask = sell_depth[0]
            bid_px = top_bid.get("price", 0.0)
            ask_px = top_ask.get("price", 0.0)
            bid_qty = top_bid.get("quantity", 0)
            ask_qty = top_ask.get("quantity", 0)

            if bid_px > 0 and ask_px > 0 and bid_qty > 0 and ask_qty > 0:
                seq = self._seq_counters.get(instrument, 0) + 1
                self._seq_counters[instrument] = seq
                quote = QuoteEvent(
                    instrument=instrument,
                    event_ts=event_ts,
                    received_ts=received_ts,
                    sequence_number=seq,
                    source=self.source_name,
                    bid_price=Decimal(str(bid_px)),
                    bid_size=int(bid_qty),
                    ask_price=Decimal(str(ask_px)),
                    ask_size=int(ask_qty),
                    monotonic_ts=receive_monotonic,
                    clock_offset_ms=offset_ms,
                    clock_uncertainty_ms=1.0,
                    allow_clock_skew=True,
                )
                events.append(quote)

        # 3. Extract Trade Event if present
        ltp = tick.get("last_price", 0.0)
        ltq = tick.get("last_traded_quantity", 0)

        if ltp > 0 and ltq > 0:
            seq = self._seq_counters.get(instrument, 0) + 1
            self._seq_counters[instrument] = seq
            trade = TradeEvent(
                instrument=instrument,
                event_ts=event_ts,
                received_ts=received_ts,
                sequence_number=seq,
                source=self.source_name,
                price=Decimal(str(ltp)),
                quantity=int(ltq),
                monotonic_ts=receive_monotonic,
                clock_offset_ms=offset_ms,
                clock_uncertainty_ms=1.0,
                allow_clock_skew=True,
            )
            events.append(trade)

        return events
