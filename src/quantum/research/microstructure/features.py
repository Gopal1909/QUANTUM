"""Microstructure feature engineering: quote stats, book imbalance, microprice, OFI, trade flow."""

import math

from .models import AggressorSide, PriceLevel, TradeEvent


def calculate_quote_stats(
    bids: list[PriceLevel], asks: list[PriceLevel]
) -> dict[str, float | None]:
    """Compute core top-of-book and depth statistics."""
    best_bid = bids[0] if bids else None
    best_ask = asks[0] if asks else None

    if best_bid is not None and best_ask is not None:
        mid_price = (best_bid.price + best_ask.price) / 2.0
        spread = best_ask.price - best_bid.price
        rel_spread = spread / mid_price if mid_price > 0 else 0.0
        spread_bps = rel_spread * 10000.0
    else:
        mid_price = None
        spread = None
        rel_spread = None
        spread_bps = None

    best_bid_size = best_bid.size if best_bid else 0.0
    best_ask_size = best_ask.size if best_ask else 0.0
    total_bid_size = sum(b.size for b in bids)
    total_ask_size = sum(a.size for a in asks)

    return {
        "mid_price": mid_price,
        "spread": spread,
        "relative_spread": rel_spread,
        "spread_bps": spread_bps,
        "best_bid_size": best_bid_size,
        "best_ask_size": best_ask_size,
        "total_bid_size": total_bid_size,
        "total_ask_size": total_ask_size,
    }


def calculate_book_imbalance(
    bids: list[PriceLevel],
    asks: list[PriceLevel],
    levels: int = 1,
    depth_weighted: bool = False,
) -> float:
    """Calculate normalized order book imbalance in [-1, +1]."""
    if levels < 1:
        raise ValueError("levels must be an integer >= 1")

    sub_bids = bids[:levels]
    sub_asks = asks[:levels]

    if depth_weighted:
        bid_vol = sum(b.size / (i + 1) for i, b in enumerate(sub_bids))
        ask_vol = sum(a.size / (i + 1) for i, a in enumerate(sub_asks))
    else:
        bid_vol = sum(b.size for b in sub_bids)
        ask_vol = sum(a.size for a in sub_asks)

    total_vol = bid_vol + ask_vol
    if total_vol <= 0 or not math.isfinite(total_vol):
        return 0.0
    return (bid_vol - ask_vol) / total_vol


def calculate_microprice(
    bids: list[PriceLevel],
    asks: list[PriceLevel],
    levels: int = 1,
) -> dict[str, float | None]:
    """Calculate the microprice and its deviation from the mid-price."""
    if not bids or not asks:
        return {"microprice": None, "microprice_deviation": None}

    if levels == 1:
        bb = bids[0]
        ba = asks[0]
        denom = bb.size + ba.size
        mid = (bb.price + ba.price) / 2.0
        if denom <= 0:
            return {"microprice": mid, "microprice_deviation": 0.0}
        # Stoikov microprice: weights opposite quote to reflect inventory pressure
        microprice = (bb.size * ba.price + ba.size * bb.price) / denom
        return {
            "microprice": microprice,
            "microprice_deviation": microprice - mid,
        }

    # Multi-level weighted microprice
    num = 0.0
    denom = 0.0
    n = min(len(bids), len(asks), levels)
    for i in range(n):
        w = 1.0 / (i + 1)
        bb = bids[i]
        ba = asks[i]
        num += w * (bb.size * ba.price + ba.size * bb.price)
        denom += w * (bb.size + ba.size)

    mid = (bids[0].price + asks[0].price) / 2.0
    if denom <= 0:
        return {"microprice": mid, "microprice_deviation": 0.0}
    micro = num / denom
    return {"microprice": micro, "microprice_deviation": micro - mid}


def calculate_ofi(
    current_bid: PriceLevel,
    current_ask: PriceLevel,
    prev_bid: PriceLevel,
    prev_ask: PriceLevel,
) -> float:
    """Calculate Order Flow Imbalance (OFI) per Cont, Kukanov & Stoikov (2014)."""
    # Bid-side queue volume change
    if current_bid.price > prev_bid.price:
        delta_bid = current_bid.size
    elif current_bid.price == prev_bid.price:
        delta_bid = current_bid.size - prev_bid.size
    else:
        delta_bid = -prev_bid.size

    # Ask-side queue volume change
    if current_ask.price < prev_ask.price:
        delta_ask = current_ask.size
    elif current_ask.price == prev_ask.price:
        delta_ask = current_ask.size - prev_ask.size
    else:
        delta_ask = -prev_ask.size

    return float(delta_bid - delta_ask)


def classify_trade_aggressor(
    trade_price: float,
    prev_trade_price: float | None = None,
    mid_price: float | None = None,
) -> AggressorSide:
    """Classify aggressor side using Quote Rule and Tick Rule (Lee-Ready heuristic)."""
    # 1. Quote Rule: compare trade price to prevailing mid-price
    if mid_price is not None and math.isfinite(mid_price):
        if trade_price > mid_price:
            return AggressorSide.BUY
        if trade_price < mid_price:
            return AggressorSide.SELL

    # 2. Tick Rule: compare to previous trade price
    if prev_trade_price is not None and math.isfinite(prev_trade_price):
        if trade_price > prev_trade_price:
            return AggressorSide.BUY
        if trade_price < prev_trade_price:
            return AggressorSide.SELL

    # 3. Indeterminate
    return AggressorSide.UNKNOWN


def compute_trade_flow_imbalance(trades: list[TradeEvent]) -> dict[str, float]:
    """Compute aggregate buyer/seller aggressive volume and net volume imbalance."""
    buy_vol = sum(t.size for t in trades if t.aggressor_side == AggressorSide.BUY)
    sell_vol = sum(t.size for t in trades if t.aggressor_side == AggressorSide.SELL)
    unknown_vol = sum(t.size for t in trades if t.aggressor_side == AggressorSide.UNKNOWN)

    net_aggressive = buy_vol - sell_vol
    total_aggressive = buy_vol + sell_vol
    vol_imbalance = net_aggressive / total_aggressive if total_aggressive > 0 else 0.0

    return {
        "buy_volume": float(buy_vol),
        "sell_volume": float(sell_vol),
        "unknown_volume": float(unknown_vol),
        "net_aggressive_volume": float(net_aggressive),
        "volume_imbalance": float(vol_imbalance),
    }
