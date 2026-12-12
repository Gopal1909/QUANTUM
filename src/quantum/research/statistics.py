"""Descriptive statistics for explicitly supplied, ordered research samples."""

import warnings
from inspect import signature
from numbers import Integral

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_complex_dtype, is_numeric_dtype
from scipy import stats
from statsmodels.tsa.stattools import adfuller, coint

_ADF_OPTIONS = {"result_object": False} if "result_object" in signature(adfuller).parameters else {}


def _sample(series: pd.Series, name: str, minimum: int, *, positive: bool = True) -> np.ndarray:
    if not isinstance(series, pd.Series):
        raise ValueError(f"{name} must be a pandas Series")
    index = series.index
    if (
        not isinstance(index, pd.DatetimeIndex)
        or index.tz is None
        or index.hasnans
        or index.has_duplicates
        or not index.is_monotonic_increasing
    ):
        raise ValueError(f"{name} requires unique, sorted timezone-aware dates")
    if len(series) < minimum:
        raise ValueError(f"{name} requires at least {minimum} observations")
    if (
        not is_numeric_dtype(series.dtype)
        or is_bool_dtype(series.dtype)
        or is_complex_dtype(series.dtype)
    ):
        raise ValueError(f"{name} must be real numeric, not bool or text")
    values = series.to_numpy(dtype=float, na_value=np.nan)
    if not np.isfinite(values).all() or (positive and (values <= 0).any()):
        raise ValueError(f"{name} must be finite, nonmissing{' and positive' if positive else ''}")
    if np.ptp(values) == 0:
        raise ValueError(f"{name} requires a nonconstant sample")
    return values


def _calculate(name, calculation):
    """Turn numerical warnings/undefined results into explicit input errors."""
    try:
        with warnings.catch_warnings(), np.errstate(all="raise"):
            warnings.simplefilter("error")
            result = calculation()
        if not np.isfinite(result).all():
            raise ValueError("nonfinite statistic")
        return result
    except (
        Warning,
        FloatingPointError,
        OverflowError,
        ZeroDivisionError,
        ValueError,
        np.linalg.LinAlgError,
    ) as exc:
        raise ValueError(f"{name} requires a finite, numerically stable sample: {exc}") from exc


def return_summary(prices: pd.Series, periods_per_year: int = 252) -> dict:
    """Summarize simple returns; count is the number of returns, not prices."""
    if (
        isinstance(periods_per_year, bool)
        or not isinstance(periods_per_year, Integral)
        or periods_per_year <= 0
    ):
        raise ValueError("periods_per_year must be a positive integer")
    values = _sample(prices, "prices", 5)

    def moments():
        returns = values[1:] / values[:-1] - 1
        if np.ptp(returns) == 0:
            raise ValueError("returns require a nonconstant sample")
        return (
            values[-1] / values[0] - 1,
            np.std(returns, ddof=1) * np.sqrt(periods_per_year),
            stats.skew(returns, bias=False),
            stats.kurtosis(returns, fisher=True, bias=False),
        )

    total, volatility, skew, kurtosis = _calculate("return_summary", moments)
    return {
        "count": int(len(values) - 1),
        "total_return": float(total),
        "annualized_volatility": float(volatility),
        "skew": float(skew),
        "excess_kurtosis": float(kurtosis),
    }


def autocorrelation(returns: pd.Series, lags: int = 5) -> dict:
    """Pearson correlation at lags 1..lags; at least three pairs per lag."""
    if isinstance(lags, bool) or not isinstance(lags, Integral) or lags < 1:
        raise ValueError("lags must be a positive integer")
    values = _sample(returns, "returns", int(lags) + 3, positive=False)
    correlations = {}
    for lag in range(1, int(lags) + 1):
        left, right = values[:-lag], values[lag:]
        if np.ptp(left) == 0 or np.ptp(right) == 0:
            raise ValueError(f"lag {lag} requires nonconstant paired returns")
        correlations[str(lag)] = float(
            _calculate(
                "autocorrelation", lambda left=left, right=right: np.corrcoef(left, right)[0, 1]
            )
        )
    return {"count": int(len(values)), "lags": correlations}


def stationarity(prices: pd.Series) -> dict:
    """ADF of price levels (constant, AIC lags); null is a unit root."""
    values = _sample(prices, "prices", 20)
    if np.ptp(np.diff(values)) == 0:
        raise ValueError("stationarity requires a nondegenerate price path")
    statistic, pvalue = _calculate(
        "stationarity", lambda: adfuller(values, regression="c", autolag="AIC", **_ADF_OPTIONS)[:2]
    )
    return {"count": int(len(values)), "statistic": float(statistic), "pvalue": float(pvalue)}


def cointegration(left: pd.Series, right: pd.Series) -> dict:
    """Engle-Granger with exact sample alignment; no imputation or pair selection."""
    first = _sample(left, "left prices", 30)
    second = _sample(right, "right prices", 30)
    if not left.index.equals(right.index):
        raise ValueError("cointegration samples must align exactly")
    options = {"return_results": False} if "return_results" in signature(coint).parameters else {}
    statistic, pvalue = _calculate(
        "cointegration", lambda: coint(first, second, trend="c", autolag="aic", **options)[:2]
    )
    return {"count": int(len(first)), "statistic": float(statistic), "pvalue": float(pvalue)}
