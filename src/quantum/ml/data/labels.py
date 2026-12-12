"""Target and label engineering for quantitative machine learning.

All targets look forward in time and are explicitly tagged with
attrs["target_label"] = True. They must NEVER be used as predictive inputs.
"""

import math
from collections.abc import Sequence

import numpy as np
import pandas as pd


def _validate_price_series(prices: pd.Series) -> None:
    if not isinstance(prices, pd.Series):
        raise ValueError("prices must be a pandas Series")
    if len(prices) == 0:
        raise ValueError("prices series cannot be empty")
    if not (prices > 0).all():
        raise ValueError("prices must be strictly positive")
    if not isinstance(prices.index, pd.DatetimeIndex) or prices.index.tz is None:
        raise ValueError("prices index must be a timezone-aware DatetimeIndex")
    if not prices.index.is_monotonic_increasing or not prices.index.is_unique:
        raise ValueError("prices index must be strictly monotonic increasing and unique")


def make_forward_returns(
    prices: pd.Series,
    horizons: Sequence[int] = (1, 5, 10, 20),
) -> pd.DataFrame:
    """Compute forward log returns over multiple bar horizons: ln(P_{t+h} / P_t)."""
    _validate_price_series(prices)
    for h in horizons:
        if not isinstance(h, int) or h <= 0:
            raise ValueError("each horizon must be a positive integer")

    data = {}
    p = prices.to_numpy()
    n = len(p)

    for h in horizons:
        col = np.full(n, np.nan, dtype=np.float64)
        if h < n:
            col[:-h] = np.log(p[h:] / p[:-h])
        data[f"fwd_ret_{h}"] = col

    df = pd.DataFrame(data, index=prices.index)
    df.attrs["target_label"] = True
    df.attrs["horizons"] = horizons
    return df


def make_forward_direction(
    prices: pd.Series,
    horizon: int = 1,
    deadband: float = 0.0,
) -> pd.DataFrame:
    """Compute forward return direction (binary or ternary deadband)."""
    _validate_price_series(prices)
    if not isinstance(horizon, int) or horizon <= 0:
        raise ValueError("horizon must be a positive integer")
    if deadband < 0:
        raise ValueError("deadband must be non-negative")

    fwd_ret = make_forward_returns(prices, horizons=[horizon])[f"fwd_ret_{horizon}"]
    col = np.full(len(prices), np.nan, dtype=np.float64)

    valid_mask = fwd_ret.notna()
    vals = fwd_ret[valid_mask].to_numpy()

    if deadband == 0.0:
        # Binary: 1 if positive return, else 0
        direction = np.where(vals > 0, 1.0, 0.0)
    else:
        # Ternary: 1 if > deadband, -1 if < -deadband, 0 if within [-deadband, deadband]
        direction = np.where(vals > deadband, 1.0, np.where(vals < -deadband, -1.0, 0.0))

    col[valid_mask] = direction

    df = pd.DataFrame({f"dir_{horizon}": col}, index=prices.index)
    df.attrs["target_label"] = True
    df.attrs["horizon"] = horizon
    df.attrs["deadband"] = deadband
    return df


def make_forward_volatility(
    prices: pd.Series,
    horizon: int = 5,
    periods_per_year: float = 252.0,
) -> pd.DataFrame:
    """Compute forward realized volatility of 1-step returns over horizon h."""
    _validate_price_series(prices)
    if not isinstance(horizon, int) or horizon <= 1:
        raise ValueError("horizon must be an integer >= 2")
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")

    p = prices.to_numpy()
    n = len(p)
    log_1step_ret = np.full(n, np.nan, dtype=np.float64)
    log_1step_ret[1:] = np.log(p[1:] / p[:-1])

    fwd_vol = np.full(n, np.nan, dtype=np.float64)
    ann_factor = math.sqrt(periods_per_year)

    for i in range(n - horizon):
        window = log_1step_ret[i + 1 : i + 1 + horizon]
        if not np.isnan(window).any():
            fwd_vol[i] = np.std(window, ddof=1) * ann_factor

    df = pd.DataFrame({f"fwd_vol_{horizon}": fwd_vol}, index=prices.index)
    df.attrs["target_label"] = True
    df.attrs["horizon"] = horizon
    return df
