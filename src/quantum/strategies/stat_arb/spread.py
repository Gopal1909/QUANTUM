"""Spread construction, hedge ratio estimation, and mean-reversion analytics."""

import math
from typing import Literal

import numpy as np
import pandas as pd


def _validate_aligned_series(
    series_y: pd.Series, series_x: pd.Series, positive: bool = False
) -> tuple[pd.Series, pd.Series]:
    if not isinstance(series_y, pd.Series) or not isinstance(series_x, pd.Series):
        raise ValueError("Inputs must be pandas Series")
    if not series_y.index.equals(series_x.index):
        # Align series by exact index intersection
        joined = pd.concat([series_y, series_x], axis=1, join="inner").dropna()
        if len(joined) < 3:
            raise ValueError("Insufficient overlapping observations between series")
        y = joined.iloc[:, 0]
        x = joined.iloc[:, 1]
    else:
        y = series_y
        x = series_x

    if y.isna().any() or x.isna().any():
        raise ValueError("Series contain NaN or missing values")
    if (
        not np.isfinite(y.to_numpy(dtype=float)).all()
        or not np.isfinite(x.to_numpy(dtype=float)).all()
    ):
        raise ValueError("Series contain non-finite values")
    if positive and ((y <= 0).any() or (x <= 0).any()):
        raise ValueError("Series must be strictly positive for log transformation")
    return y, x


def estimate_hedge_ratio(
    series_y: pd.Series, series_x: pd.Series, method: Literal["ols", "log_ols", "tls"] = "ols"
) -> tuple[float, float]:
    """Estimate hedge ratio (beta) and intercept (alpha) for y = alpha + beta * x + eps.

    Returns:
        tuple[float, float]: (beta, alpha)
    """
    if method not in {"ols", "log_ols", "tls"}:
        raise ValueError(f"Unknown estimation method: {method}")

    y_series, x_series = _validate_aligned_series(
        series_y, series_x, positive=(method == "log_ols")
    )

    if method == "log_ols":
        y = np.log(y_series.to_numpy(dtype=float))
        x = np.log(x_series.to_numpy(dtype=float))
    else:
        y = y_series.to_numpy(dtype=float)
        x = x_series.to_numpy(dtype=float)

    if np.ptp(x) == 0:
        raise ValueError("Independent variable x has zero variance")

    if method in {"ols", "log_ols"}:
        # OLS regression: y = beta * x + alpha
        # Cov(x, y) / Var(x)
        x_mean = np.mean(x)
        y_mean = np.mean(y)
        var_x = np.var(x, ddof=1)
        if var_x <= 0:
            raise ValueError("Zero variance in independent variable")
        cov_xy = np.cov(x, y, ddof=1)[0, 1]
        beta = float(cov_xy / var_x)
        alpha = float(y_mean - beta * x_mean)
        return beta, alpha
    else:
        # Total Least Squares (Orthogonal Distance Regression)
        # Principal component of [x - x_mean, y - y_mean]
        x_mean = np.mean(x)
        y_mean = np.mean(y)
        data = np.column_stack([x - x_mean, y - y_mean])
        _, _, vh = np.linalg.svd(data)
        # Normal vector to line is vh[1]
        # vh[1][0] * (x - x_mean) + vh[1][1] * (y - y_mean) = 0
        if abs(vh[1, 1]) < 1e-12:
            raise ValueError("Degenerate vertical relationship in TLS")
        beta = float(-vh[1, 0] / vh[1, 1])
        alpha = float(y_mean - beta * x_mean)
        return beta, alpha


def calculate_spread(
    series_y: pd.Series,
    series_x: pd.Series,
    hedge_ratio: float,
    intercept: float = 0.0,
    log_prices: bool = False,
) -> pd.Series:
    """Construct spread: y - hedge_ratio * x - intercept (or in log space)."""
    if isinstance(hedge_ratio, bool) or not math.isfinite(hedge_ratio):
        raise ValueError("hedge_ratio must be a finite number")
    if isinstance(intercept, bool) or not math.isfinite(intercept):
        raise ValueError("intercept must be a finite number")

    y, x = _validate_aligned_series(series_y, series_x, positive=log_prices)
    if log_prices:
        return np.log(y) - hedge_ratio * np.log(x) - intercept
    return y - hedge_ratio * x - intercept


def rolling_hedge_ratio(
    series_y: pd.Series, series_x: pd.Series, window: int, log_prices: bool = False
) -> pd.Series:
    """Calculate causal rolling OLS hedge ratio (beta)."""
    if type(window) is not int or window < 3:
        raise ValueError("window must be an integer >= 3")

    y, x = _validate_aligned_series(series_y, series_x, positive=log_prices)
    if log_prices:
        y = np.log(y)
        x = np.log(x)

    # Rolling Cov(x, y) / Rolling Var(x)
    rolling_cov = x.rolling(window, min_periods=window).cov(y)
    rolling_var = x.rolling(window, min_periods=window).var(ddof=1)
    beta = rolling_cov / rolling_var.where(rolling_var > 0, np.nan)
    return beta


def calculate_zscore(spread: pd.Series, lookback: int) -> pd.Series:
    """Calculate rolling z-score of spread: (spread - mean) / std."""
    if type(lookback) is not int or lookback < 2:
        raise ValueError("lookback must be an integer >= 2")
    if not isinstance(spread, pd.Series):
        raise ValueError("spread must be a pandas Series")

    rolling_mean = spread.rolling(lookback, min_periods=lookback).mean()
    rolling_std = spread.rolling(lookback, min_periods=lookback).std(ddof=1)
    z = (spread - rolling_mean) / rolling_std.where(rolling_std > 0, np.nan)
    return z


def estimate_half_life(spread: pd.Series) -> float:
    """Estimate mean-reversion half-life via Ornstein-Uhlenbeck AR(1) specification:

    Delta S_t = lambda * S_{t-1} + mu + eps_t
    half_life = -ln(2) / lambda

    Raises ValueError if lambda >= 0 (spread is non-mean-reverting or explosive).
    """
    if not isinstance(spread, pd.Series):
        raise ValueError("spread must be a pandas Series")
    values = spread.dropna().to_numpy(dtype=float)
    if len(values) < 10:
        raise ValueError("At least 10 observations required to estimate half-life")
    if not np.isfinite(values).all():
        raise ValueError("Spread contains non-finite values")

    # Delta S_t = S_t - S_{t-1}
    delta_s = values[1:] - values[:-1]
    lag_s = values[:-1]

    # Regress delta_s on lag_s with constant: delta_s = lambda * lag_s + mu
    # Cov(lag_s, delta_s) / Var(lag_s)
    var_lag = np.var(lag_s, ddof=1)
    if var_lag <= 0:
        raise ValueError("Spread has zero variance; cannot estimate half-life")

    cov = np.cov(lag_s, delta_s, ddof=1)[0, 1]
    lam = cov / var_lag

    if lam >= 0:
        raise ValueError(
            f"Spread is non-mean-reverting (lambda={lam:.6g} >= 0; unit root or divergent)"
        )

    half_life = float(-math.log(2) / lam)
    if not math.isfinite(half_life) or half_life <= 0:
        raise ValueError("Computed non-positive or non-finite half-life")
    return half_life
