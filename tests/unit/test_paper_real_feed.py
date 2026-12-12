"""Unit tests for authorized real-market-data connector (Zerodha Kite WebSocket / REST protocol)."""

import os
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from quantum.paper.feed.live_connector import KiteMarketDataConnector
from quantum.paper.feed.models import QuoteEvent, TradeEvent

T_KOLKATA = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def make_sample_kite_tick(
    token=256265, ltp=1500.50, bid=1500.45, ask=1500.55, bid_qty=500, ask_qty=300
):
    """Authentic structure of a parsed Kite Connect binary/JSON market quote tick."""
    return {
        "instrument_token": token,
        "mode": "full",
        "last_price": ltp,
        "last_traded_quantity": 25,
        "average_traded_price": 1502.10,
        "volume_traded": 125000,
        "total_buy_quantity": 45000,
        "total_sell_quantity": 38000,
        "ohlc": {"open": 1495.0, "high": 1510.0, "low": 1492.0, "close": 1498.0},
        "depth": {
            "buy": [
                {"quantity": bid_qty, "price": bid, "orders": 5},
                {"quantity": 200, "price": bid - 0.05, "orders": 2},
            ],
            "sell": [
                {"quantity": ask_qty, "price": ask, "orders": 3},
                {"quantity": 150, "price": ask + 0.05, "orders": 4},
            ],
        },
        "timestamp": datetime(2026, 1, 1, 9, 15, 0),  # Naive exchange time (Asia/Kolkata)
    }


def test_kite_connector_requires_configuration_and_environment_credentials():
    # When no credentials in env or config, raises error
    if "KITE_API_KEY" in os.environ:
        del os.environ["KITE_API_KEY"]
    if "KITE_ACCESS_TOKEN" in os.environ:
        del os.environ["KITE_ACCESS_TOKEN"]

    with pytest.raises(ValueError, match="API key and access token must be provided"):
        KiteMarketDataConnector(token_map={256265: "NSE:INFY"})


def test_kite_connector_normalizes_real_ticks_into_causal_quote_and_trade_events():
    connector = KiteMarketDataConnector(
        api_key="mock",
        access_token="tok",
        token_map={256265: "NSE:INFY", 738561: "NSE:RELIANCE"},
    )

    tick = make_sample_kite_tick(token=256265, ltp=1500.50, bid=1500.45, ask=1500.55)
    received_now = datetime(2026, 1, 1, 3, 45, 1, tzinfo=UTC)  # 09:15:01 IST is 03:45:01 UTC

    events = connector.parse_tick(tick, receive_time=received_now)

    assert len(events) == 2  # Emits both QuoteEvent (top of book) and TradeEvent (last trade)
    quote, trade = events[0], events[1]

    # Quote verification
    assert isinstance(quote, QuoteEvent)
    assert quote.instrument == "NSE:INFY"
    assert quote.bid_price == Decimal("1500.45")
    assert quote.ask_price == Decimal("1500.55")
    assert quote.bid_size == 500
    assert quote.ask_size == 300
    assert quote.event_ts.tzinfo is not None
    assert quote.received_ts >= quote.event_ts
    assert quote.source == "zerodha_kite_feed"

    # Trade verification
    assert isinstance(trade, TradeEvent)
    assert trade.instrument == "NSE:INFY"
    assert trade.price == Decimal("1500.50")
    assert trade.quantity == 25


def test_kite_connector_handles_unmapped_token_and_malformed_depth_gracefully():
    connector = KiteMarketDataConnector(
        api_key="mock",
        access_token="tok",
        token_map={256265: "NSE:INFY"},
    )

    # Unknown token -> ignored / returns empty list
    unknown_tick = make_sample_kite_tick(token=999999)
    events = connector.parse_tick(unknown_tick)
    assert len(events) == 0

    # Malformed depth (empty buy book)
    malformed_tick = make_sample_kite_tick(token=256265)
    malformed_tick["depth"]["buy"] = []
    events_malformed = connector.parse_tick(malformed_tick)
    # Only trade event emitted, invalid quote skipped
    assert len(events_malformed) == 1
    assert isinstance(events_malformed[0], TradeEvent)
