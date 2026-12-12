"""Point-in-time causal feature engineering for quantitative trading."""

import math

import numpy as np
import pandas as pd


def build_causal_features(
    ohlcv: pd.DataFrame,
    periods_per_year: float = 252.0,
) -> pd.DataFrame:
    """Extract strictly causal technical, volume, and volatility features from OHLCV bars.

    Every feature at index t is computed strictly from observations in (-inf, t].
    No future data or centered rolling windows are permitted.
    """
    if not isinstance(ohlcv, pd.DataFrame):
        raise ValueError("ohlcv must be a pandas DataFrame")

    required_cols = {"open", "high", "low", "close", "volume"}
    if not required_cols.issubset(ohlcv.columns):
        raise ValueError(f"ohlcv must contain {required_cols}")

    if not isinstance(ohlcv.index, pd.DatetimeIndex) or ohlcv.index.tz is None:
        raise ValueError("ohlcv index must be a timezone-aware DatetimeIndex")

    if not ohlcv.index.is_monotonic_increasing or not ohlcv.index.is_unique:
        raise ValueError("ohlcv index must be strictly monotonic increasing and unique")

    close = ohlcv["close"]
    high = ohlcv["high"]
    low = ohlcv["low"]
    volume = ohlcv["volume"]

    features = pd.DataFrame(index=ohlcv.index)

    # 1. Lagged returns: ln(P_t / P_{t-k})
    for k in (1, 5, 10, 20):
        features[f"ret_{k}"] = np.log(close / close.shift(k))

    # 2. Rolling realized volatility of 1-step returns (annualized)
    ret_1 = features["ret_1"]
    ann_factor = math.sqrt(periods_per_year)
    features["realized_vol_20"] = ret_1.rolling(20).std(ddof=1) * ann_factor

    # 3. Range-based Parkinson volatility proxy
    log_hl = np.log(high / low)
    features["parkinson_vol"] = np.sqrt((log_hl**2) / (4.0 * math.log(2.0))) * ann_factor

    # 4. Volume momentum / ratio to 20-bar moving average
    vol_ma20 = volume.rolling(20).mean()
    features["volume_ratio_20"] = volume / vol_ma20

    # 5. Trend strength / MACD proxy: (EMA12 - EMA26) / close
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    features["trend_strength"] = (ema12 - ema26) / close

    features.attrs["causal"] = True
    features.attrs["periods_per_year"] = periods_per_year
    return features
