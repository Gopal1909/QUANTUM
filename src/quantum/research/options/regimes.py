"""Causal, descriptive volatility-regime baseline for research only."""

from numbers import Real

import numpy as np
import pandas as pd


def volatility_regimes(
    estimates: pd.Series,
    *,
    lookback: int = 60,
    min_periods: int = 20,
    low_quantile: float = 0.25,
    high_quantile: float = 0.75,
) -> pd.DataFrame:
    """Label volatility using only the preceding ``lookback`` indexed rows.

    Thresholds are linear-interpolated quantiles of ``estimates.shift(1)``,
    requiring ``min_periods`` valid observations. LOW means strictly below
    the low threshold, HIGH strictly above the high threshold; equality is
    NORMAL, including constant zero volatility. Missing current estimates or
    insufficient history yield UNAVAILABLE. Leading NaNs represent warmup;
    an interior NaN invalidates thresholds until it leaves the prior window.
    Missing rows are never synthesized, skipped across, or filled.

    Input must be a Series of nonnegative finite real scalars (booleans are
    invalid), except numeric NaNs. Its aware DatetimeIndex must contain unique,
    strictly increasing absolute instants without NaT. Output normalizes to
    UTC, preserving the index name and leaving the input untouched.

    Causality is conditional on point-in-time/knowledge-time replayed input.
    historical_volatility returns an as-of snapshot, not a decision-time
    information boundary: using one final snapshot cannot certify historical
    availability. This function has no knowledge-time information to gate.
    Output attrs disclose this requirement and the absence of prediction or
    profitability claims. No full-sample fitting, resampling or shuffling.

    Resource bounds: at most 1,000,000 rows and lookback <= 100,000. Rolling
    quantiles use pandas' bounded-window implementation (O(n log lookback)
    time, O(n + lookback) memory), not Python per-window sorting.
    """
    if type(lookback) is not int or not 2 <= lookback <= 100_000:
        raise ValueError("lookback must be an integer in [2, 100000]")
    if type(min_periods) is not int or not 2 <= min_periods <= lookback:
        raise ValueError("min_periods must be an integer in [2, lookback]")
    for quantile in (low_quantile, high_quantile):
        if (
            isinstance(quantile, (bool, np.bool_))
            or not isinstance(quantile, Real)
            or not 0 < quantile < 1
        ):
            raise ValueError("quantile must be a finite real number strictly between 0 and 1")
    if not low_quantile < high_quantile:
        raise ValueError("low_quantile must be below high_quantile")
    if not isinstance(estimates, pd.Series):
        raise ValueError("estimates must be a Series")
    if len(estimates) > 1_000_000:
        raise ValueError("estimates cannot exceed 1000000 rows")
    if not isinstance(estimates.index, pd.DatetimeIndex) or estimates.index.tz is None:
        raise ValueError("index must be a timezone-aware DatetimeIndex")
    index = estimates.index.tz_convert("UTC")
    if index.hasnans or not index.is_unique or not index.is_monotonic_increasing:
        raise ValueError("index must be strictly increasing unique instants without NaT")
    numbers = []
    for value in estimates:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
            raise ValueError("volatility must be numeric, not boolean")
        try:
            number = float(value)
        except (ValueError, OverflowError) as exc:
            raise ValueError("Invalid volatility") from exc
        if np.isinf(number) or value < 0:
            raise ValueError("volatility must be finite and nonnegative, or NaN")
        numbers.append(number)
    values = pd.Series(numbers, index=index, dtype=float, name="volatility")
    prior = values.shift(1).rolling(lookback, min_periods=min_periods)
    result = pd.DataFrame(
        {
            "volatility": values,
            "low_threshold": prior.quantile(low_quantile),
            "high_threshold": prior.quantile(high_quantile),
        }
    )
    # Leading NaNs are estimator warmup; later gaps invalidate every containing
    # prior window rather than silently dropping a missing observation.
    interior_missing = values.isna() & values.notna().cummax()
    tainted = interior_missing.shift(1, fill_value=False).rolling(lookback, min_periods=1).max()
    result.loc[tainted.astype(bool), ["low_threshold", "high_threshold"]] = np.nan
    result["regime"] = "UNAVAILABLE"
    ready = result.notna().all(axis=1)
    result.loc[ready, "regime"] = "NORMAL"
    result.loc[ready & (values < result.low_threshold), "regime"] = "LOW"
    result.loc[ready & (values > result.high_threshold), "regime"] = "HIGH"
    result.attrs = {
        "point_in_time_requirement": (
            "Input estimates must be point-in-time or knowledge-time replayed; "
            "an as-of historical_volatility snapshot is not a decision-time data boundary."
        ),
        "research_only": True,
        "limitations": "Descriptive labels only; no prediction or profitability claim.",
    }
    return result
