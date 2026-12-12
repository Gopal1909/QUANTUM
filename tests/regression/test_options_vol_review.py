"""Regression coverage for the historical-volatility review blockers."""

from decimal import Decimal, localcontext

import numpy as np
import pandas as pd
import pytest

from quantum.research.options.historical_volatility import historical_volatility


def test_close_variance_forgets_extremes_outside_the_current_window():
    times = pd.date_range("2025-01-01", periods=6, tz="UTC")
    frame = pd.DataFrame(
        {
            "timestamp": times,
            "available_at": times,
            "close": [1e-300, 1e300, 100, 101, 102, 103],
        }
    )
    with localcontext() as context:
        context.prec = 80
        prices = [Decimal(value) for value in (100, 101, 102, 103)]
        returns = [(right / left).ln() for left, right in zip(prices[:-1], prices[1:], strict=True)]
        expected = [
            float(((left - right) ** 2 / 2 * 252).sqrt())
            for left, right in zip(returns[:-1], returns[1:], strict=True)
        ]
    result = historical_volatility(frame, window=2, as_of=times[-1])
    assert result.iloc[:2].isna().all()
    np.testing.assert_allclose(result.iloc[-2:], expected, rtol=1e-12, atol=0)
    suffix = historical_volatility(frame.iloc[2:], window=2, as_of=times[-1])
    np.testing.assert_array_equal(result.iloc[-2:], suffix.iloc[-2:])


@pytest.mark.parametrize("method", ["close", "parkinson", "garman_klass", "rogers_satchell"])
@pytest.mark.parametrize("unused_tail", [False, True])
def test_exact_ohlc_envelope_is_checked_before_float_conversion(method, unused_tail):
    times = pd.date_range("2025-01-01", periods=3, tz="UTC")
    base = 2**53
    frame = pd.DataFrame(
        {
            "timestamp": times,
            "available_at": times,
            "open": [base + 1] * 3,
            "close": [base + 1] * 3,
            "high": [base] * 3,
            "low": [base] * 3,
        }
    )
    if unused_tail:
        frame.loc[:1, ["open", "close"]] = base
    original = frame.copy(deep=True)
    cutoff = times[1] if unused_tail else times[-1]
    with pytest.raises(ValueError, match="Invalid OHLC: price exceeds high"):
        historical_volatility(frame, method=method, window=2, as_of=cutoff)
    pd.testing.assert_frame_equal(frame, original)


@pytest.mark.parametrize("max_age_seconds", [0, 1])
@pytest.mark.parametrize("timezone", ["UTC", "Asia/Kolkata"])
def test_freshness_rejects_one_nanosecond_past_inclusive_boundary(max_age_seconds, timezone):
    times = pd.date_range("2025-01-01", periods=3, tz=timezone)
    frame = pd.DataFrame({"timestamp": times, "available_at": times, "close": [100, 101, 102]})
    boundary = times[-1] + pd.Timedelta(seconds=max_age_seconds)
    historical_volatility(frame, window=2, as_of=boundary, max_age_seconds=max_age_seconds)
    with pytest.raises(ValueError, match="stale"):
        historical_volatility(
            frame,
            window=2,
            as_of=boundary + pd.Timedelta(nanoseconds=1),
            max_age_seconds=max_age_seconds,
        )
