"""Trailing annualized historical volatility for research, not forecasts."""

from datetime import datetime
from numbers import Real

import numpy as np
import pandas as pd


def _instant(value: datetime, name: str) -> pd.Timestamp:
    if not isinstance(value, datetime) or pd.isna(value):
        raise ValueError(f"{name} must be a timezone-aware datetime")
    try:
        result = pd.Timestamp(value)
        if result.tzinfo is None or result.utcoffset() is None:
            raise ValueError(f"{name} must be timezone-aware")
        return result.tz_convert("UTC")
    except (TypeError, OverflowError) as exc:
        raise ValueError(f"Invalid {name}") from exc


def _number(value: float, name: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number, not boolean")
    try:
        number = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"Invalid {name}") from exc
    if not np.isfinite(number) or number < 0 or (number == 0 and not allow_zero):
        raise ValueError(f"{name} must be finite and {'nonnegative' if allow_zero else 'positive'}")
    return number


def _validated_frame(frame: pd.DataFrame, method: str) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame) or not frame.columns.is_unique:
        raise ValueError("frame must be a DataFrame with unique columns")
    required = {"timestamp", "available_at"} | {
        "close": {"close"},
        "parkinson": {"high", "low"},
        "garman_klass": {"open", "high", "low", "close"},
        "rogers_satchell": {"open", "high", "low", "close"},
    }[method]
    if not required.issubset(frame.columns):
        raise ValueError(f"Missing required columns: {sorted(required - set(frame.columns))}")
    output = frame.copy(deep=True).reset_index(drop=True)
    for name in ("timestamp", "available_at"):
        output[name] = pd.DatetimeIndex([_instant(value, name) for value in frame[name]], tz="UTC")
    if not output.timestamp.is_monotonic_increasing or output.timestamp.duplicated().any():
        raise ValueError("timestamp must be strictly chronological without duplicates")
    if (output.available_at < output.timestamp).any():
        raise ValueError("available_at cannot precede timestamp")
    if "symbol" in output:
        if any(not isinstance(value, str) or not value.strip() for value in output.symbol):
            raise ValueError("symbol must be a nonempty string")
        if output.symbol.nunique() > 1:
            raise ValueError("Only one symbol is supported")
    prices = {
        name: output[name].tolist() for name in ("open", "high", "low", "close") if name in output
    }
    converted = {
        name: [_number(value, name) for value in values] for name, values in prices.items()
    }
    # Compare original scalar values before binary64 conversion can erase violations.
    if (
        "high" in prices
        and "low" in prices
        and any(high < low for high, low in zip(prices["high"], prices["low"], strict=True))
    ):
        raise ValueError("Invalid OHLC: high below low")
    for name in ("open", "close"):
        if name not in prices:
            continue
        if "high" in prices and any(
            price > high for price, high in zip(prices[name], prices["high"], strict=True)
        ):
            raise ValueError("Invalid OHLC: price exceeds high")
        if "low" in prices and any(
            price < low for price, low in zip(prices[name], prices["low"], strict=True)
        ):
            raise ValueError("Invalid OHLC: price below low")
    for name, values in converted.items():
        output[name] = values
    return output


def _log_ratio(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    """Use log1p near equality without overflowing extreme price ratios."""
    result = np.log(numerator) - np.log(denominator)
    # Positive inputs make subtraction safe; halve first for a safe proximity test.
    near = abs(numerator / 2 - denominator / 2) <= denominator / 4
    result.loc[near] = np.log1p(
        (numerator.loc[near] - denominator.loc[near]) / denominator.loc[near]
    )
    return result


def _nonnegative_variance(values: pd.Series, scale: pd.Series) -> pd.Series:
    """Permit only roundoff-sized cancellation (64 eps times term magnitude)."""
    tolerance = 64 * np.finfo(float).eps * scale
    if not np.isfinite(values).all() or (values < -tolerance).any():
        raise ValueError("Nonfinite or materially negative variance estimate")
    return values.where(values >= 0, 0.0)


def historical_volatility(
    frame: pd.DataFrame,
    *,
    window: int = 20,
    periods_per_year: float = 252,
    method: str = "close",
    as_of: datetime,
    max_age_seconds: float | None = None,
) -> pd.Series:
    """Estimate annualized volatility from a single historical price series.

    ``close`` uses the sample variance (fixed ddof=1) of ``window`` close
    log returns, requiring window+1 eligible closes. ``parkinson`` averages
    log(H/L)^2 / (4 log(2)); ``garman_klass`` averages
    0.5 log(H/L)^2 - (2 log(2)-1) log(C/O)^2; ``rogers_satchell`` averages
    log(H/O) log(H/C) + log(L/O) log(L/C). Range methods need ``window``
    bars. All methods return sqrt(variance * periods_per_year), with explicit
    NaN warmup, and valid zero variance remains zero. window must be >=2.

    Validate the ENTIRE supplied envelope, including unused future rows,
    before selecting timestamp <= as_of AND available_at <= as_of. Aware
    datetime inputs are normalized to UTC, including DST folds. Strings,
    naive times, duplicate/unsorted observation instants, multiple symbols,
    nonnumeric/boolean/nonpositive/nonfinite prices and inconsistent OHLC
    are refused, never repaired. Only method-required prices are mandatory;
    every supplied OHLC column is validated. Availability cannot precede
    observation; knowledge times need not themselves be monotonic.

    Output is a UTC timestamp-indexed Series over eligible rows only. It is
    an as-of snapshot, NOT a knowledge-time replay: earlier output points may
    incorporate bars learned after their event time but by this as_of. Close
    returns bridge consecutive eligible closes; no absent rows are synthesized.
    max_age_seconds optionally refuses a stale latest eligible observation
    (age from event time, inclusive boundary); no eligible observation fails
    that check. Without freshness checking an empty selection returns empty.

    Annualization ASSUMES comparable regularly sampled trading periods and
    a caller-appropriate periods_per_year. No exchange calendar, holiday,
    overnight-gap or interval-regularity certification is performed; weekend
    gaps are allowed. Range estimators describe intrabar variation, not
    close-to-close overnight risk; Parkinson/GK assume negligible drift and
    no opening jumps, RS allows drift but not missing overnight variation.
    No filling, resampling, return scaling by elapsed time or forecasts.
    GK/RS cancellation is zeroed only within 64 binary64 eps times the sum
    of term magnitudes; materially negative/nonfinite contributions fail.
    """
    if type(window) is not int or window < 2:
        raise ValueError("window must be an integer >= 2 (sample variance needs two returns)")
    periods_per_year = _number(periods_per_year, "periods_per_year")
    if not isinstance(method, str) or method not in {
        "close",
        "parkinson",
        "garman_klass",
        "rogers_satchell",
    }:
        raise ValueError("Unknown historical volatility method")
    cutoff = _instant(as_of, "as_of")
    if max_age_seconds is not None:
        max_age_seconds = _number(max_age_seconds, "max_age_seconds", allow_zero=True)
    frame = _validated_frame(frame, method)
    frame = frame.loc[(frame.timestamp <= cutoff) & (frame.available_at <= cutoff)]
    if max_age_seconds is not None:
        if frame.empty:
            raise ValueError("No eligible observation for freshness check")
        # Compare exact integer nanoseconds against the validated binary64 limit
        # as a rational number; neither total_seconds nor float scaling preserves ns.
        age_ns = (cutoff - frame.timestamp.iloc[-1]).value
        limit_numerator, limit_denominator = max_age_seconds.as_integer_ratio()
        if age_ns * limit_denominator > limit_numerator * 1_000_000_000:
            raise ValueError("Latest eligible observation is stale")
    index = pd.DatetimeIndex(frame.timestamp, name="timestamp")
    if frame.empty:
        return pd.Series(index=index, dtype=float, name="historical_volatility")
    if method == "close":
        closes = pd.Series(frame.close.to_numpy(), index=index)
        # Recompute each bounded window independently: O(n * window) time and
        # O(window) working memory, with no residual state from departed extremes.
        variance = (
            _log_ratio(closes, closes.shift())
            .rolling(window)
            .apply(lambda values: np.var(values, ddof=1), raw=True)
        )
    else:
        prices = {
            key: pd.Series(frame[key].to_numpy(), index=index)
            for key in frame.columns
            if key in {"open", "high", "low", "close"}
        }
        hl = _log_ratio(prices["high"], prices["low"])
        if method == "parkinson":
            contribution = hl**2 / (4 * np.log(2))
        elif method == "garman_klass":
            co = _log_ratio(prices["close"], prices["open"])
            contribution = 0.5 * hl**2 - (2 * np.log(2) - 1) * co**2
            contribution = _nonnegative_variance(
                contribution, 0.5 * hl**2 + (2 * np.log(2) - 1) * co**2
            )
        else:
            ho = _log_ratio(prices["high"], prices["open"])
            hc = _log_ratio(prices["high"], prices["close"])
            lo = _log_ratio(prices["low"], prices["open"])
            lc = _log_ratio(prices["low"], prices["close"])
            contribution = _nonnegative_variance(ho * hc + lo * lc, abs(ho * hc) + abs(lo * lc))
        variance = contribution.rolling(window).mean()
    result = (np.sqrt(variance) * np.sqrt(periods_per_year)).rename("historical_volatility")
    if np.isinf(result).any():
        raise ValueError("Nonfinite volatility estimate")
    return result
