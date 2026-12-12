"""Market data routes: watchlist, live quotes, order books, and price history."""

import re
from decimal import Decimal

from fastapi import APIRouter, HTTPException

from quantum.api.state import get_app_state

router = APIRouter(prefix="/market", tags=["Market"])


@router.get("/watchlist")
def get_watchlist():
    state = get_app_state()
    items = []
    for sym, provider in state.providers.items():
        mid = state.paper_engine.latest_prices.get(sym, Decimal("0.0"))
        items.append(
            {
                "symbol": sym,
                "last_price": float(mid),
                "spread": float(provider.half_spread * 2),
                "status": "ONLINE",
            }
        )
    return {"watchlist": items}


@router.get("/quotes")
def get_latest_quotes():
    state = get_app_state()
    quotes = {}
    for sym in state.providers:
        px = state.paper_engine.latest_prices.get(sym)
        quotes[sym] = float(px) if px else None
    return {"quotes": quotes, "timestamp": str(state.paper_engine.monitor.last_received_ts or "")}


@router.get("/history/{instrument}")
def get_price_history(instrument: str, bars: int = 50):
    if not re.match(r"^[A-Z0-9_]+:[A-Z0-9_]+$", instrument):
        raise HTTPException(
            status_code=400, detail="Invalid instrument format. Expected EXCHANGE:SYMBOL"
        )
    state = get_app_state()
    p = state.providers.get(instrument)
    base_px = float(p.current_price) if p else 100.0
    # Generate realistic sample historical candle bars
    data = []
    for i in range(bars):
        o = base_px + (i - bars / 2) * 0.5
        c = o + 0.2
        h = max(o, c) + 0.3
        low_val = min(o, c) - 0.3
        data.append(
            {
                "time": f"2026-01-01T{9 + i // 60:02d}:{i % 60:02d}:00Z",
                "open": o,
                "high": h,
                "low": low_val,
                "close": c,
                "volume": 1000 + i * 10,
            }
        )
    return {"instrument": instrument, "bars": data}
