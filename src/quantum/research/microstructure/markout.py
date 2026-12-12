"""Multi-horizon markout and adverse selection analytics for market microstructure."""

from bisect import bisect_left
from datetime import datetime, timedelta
from typing import Any

from .models import AggressorSide


def calculate_trade_markouts(
    fill_price: float,
    trade_time: datetime,
    aggressor_side: AggressorSide,
    future_times: list[datetime],
    future_mids: list[float],
    horizons_seconds: list[float] | None = None,
    pre_trade_mid: float | None = None,
) -> dict[str, Any]:
    """Calculate post-trade mid-price markouts across configurable forward horizons."""
    if horizons_seconds is None:
        horizons_seconds = [0.1, 1.0, 5.0, 30.0, 60.0, 300.0]

    if len(future_times) != len(future_mids):
        raise ValueError("future_times and future_mids must have identical lengths")

    s = (
        1.0
        if aggressor_side == AggressorSide.BUY
        else -1.0
        if aggressor_side == AggressorSide.SELL
        else 0.0
    )

    baseline_mid = (
        pre_trade_mid
        if pre_trade_mid is not None
        else future_mids[0]
        if future_mids
        else fill_price
    )

    results = {}
    for h in horizons_seconds:
        target_dt = trade_time + timedelta(seconds=h)
        idx = bisect_left(future_times, target_dt)

        if idx < len(future_times):
            m_h = future_mids[idx]
            aggressor_markout = s * (m_h - fill_price)
            passive_markout = s * (fill_price - m_h)
            adverse_selection = s * (m_h - baseline_mid)

            results[f"{h}s"] = {
                "horizon_seconds": h,
                "target_time": target_dt.isoformat(),
                "actual_time": future_times[idx].isoformat(),
                "post_mid": float(m_h),
                "aggressor_markout": float(aggressor_markout),
                "passive_markout": float(passive_markout),
                "adverse_selection": float(adverse_selection),
            }
        else:
            results[f"{h}s"] = {
                "horizon_seconds": h,
                "status": "HORIZON_EXCEEDS_DATASET",
            }

    return {
        "trade_time": trade_time.isoformat(),
        "fill_price": float(fill_price),
        "aggressor_side": aggressor_side.value,
        "horizons": results,
    }
