"""Liquidity, order-book slope, and price impact analytics."""

from typing import Any

import numpy as np

from .models import AggressorSide, PriceLevel


def calculate_order_book_slope(levels: list[PriceLevel]) -> float:
    """Measure order book depth accumulation rate relative to price distance."""
    if len(levels) < 2:
        return 0.0

    best_price = levels[0].price
    total_depth = sum(lvl.size for lvl in levels)
    max_price_distance = abs(levels[-1].price - best_price)

    if max_price_distance <= 0:
        return 0.0
    return float(total_depth / max_price_distance)


def decompose_price_impact(
    fill_price: float,
    pre_mid: float,
    post_mid: float,
    side: AggressorSide,
) -> dict[str, float]:
    """Decompose trade price movement into temporary and permanent impact."""
    s = 1.0 if side == AggressorSide.BUY else -1.0 if side == AggressorSide.SELL else 0.0

    total_impact = s * (fill_price - pre_mid)
    temporary_impact = s * (fill_price - post_mid)
    permanent_impact = s * (post_mid - pre_mid)

    return {
        "total_impact": float(total_impact),
        "temporary_impact": float(temporary_impact),
        "permanent_impact": float(permanent_impact),
    }


def calculate_kyle_lambda(
    signed_volumes: list[float] | np.ndarray,
    price_changes: list[float] | np.ndarray,
) -> dict[str, Any]:
    """Estimate Kyle's Lambda (price impact per unit of signed volume)."""
    v = np.asarray(signed_volumes, dtype=float)
    dp = np.asarray(price_changes, dtype=float)

    if len(v) != len(dp) or len(v) < 2:
        raise ValueError("Equal length arrays (>=2) required for impact regression")

    denom = np.dot(v, v)
    if denom <= 0:
        raise ValueError("Zero variance in signed volumes")

    lam = float(np.dot(v, dp) / denom)

    residuals = dp - lam * v
    ss_tot = np.dot(dp, dp)
    ss_res = np.dot(residuals, residuals)
    r2 = float(1.0 - (ss_res / ss_tot)) if ss_tot > 0 else 0.0

    return {
        "kyle_lambda": lam,
        "r_squared": max(0.0, r2),
        "observations": len(v),
    }
