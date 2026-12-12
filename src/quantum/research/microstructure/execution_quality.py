"""Execution quality analytics: effective spread, realized spread, and price slippage."""

from typing import Any

from .models import AggressorSide


def calculate_execution_quality(
    fill_price: float,
    pre_trade_mid: float,
    post_trade_mid: float,
    side: AggressorSide,
    quoted_bid: float | None = None,
    quoted_ask: float | None = None,
) -> dict[str, Any]:
    """Calculate institutional execution quality metrics with exact spread decomposition.

    Identity:
        effective_spread = realized_spread + price_impact
    """
    s = 1.0 if side == AggressorSide.BUY else -1.0 if side == AggressorSide.SELL else 0.0

    eff_spread = 2.0 * s * (fill_price - pre_trade_mid)
    real_spread = 2.0 * s * (fill_price - post_trade_mid)
    price_impact = 2.0 * s * (post_trade_mid - pre_trade_mid)

    if quoted_bid is not None and quoted_ask is not None:
        q_spread = quoted_ask - quoted_bid
        if side == AggressorSide.BUY:
            slippage = fill_price - quoted_ask
        elif side == AggressorSide.SELL:
            slippage = quoted_bid - fill_price
        else:
            slippage = 0.0
    else:
        q_spread = None
        slippage = None

    return {
        "effective_spread": float(eff_spread),
        "realized_spread": float(real_spread),
        "price_impact": float(price_impact),
        "quoted_spread": float(q_spread) if q_spread is not None else None,
        "price_slippage": float(slippage) if slippage is not None else None,
        "effective_spread_bps": float(eff_spread / pre_trade_mid * 10000.0)
        if pre_trade_mid > 0
        else 0.0,
    }
