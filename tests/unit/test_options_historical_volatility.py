"""Independent formula and point-in-time tests for historical volatility."""

from datetime import UTC, datetime
from math import log, sqrt
from statistics import stdev

import numpy as np
import pandas as pd
import pytest

from quantum.research.options.historical_volatility import historical_volatility


def bars(n=5):
    timestamps = pd.date_range("2025-01-01", periods=n, tz="UTC")
    return pd.DataFrame(
        {"timestamp": timestamps, "available_at": timestamps, "close": [100, 110, 99, 108, 105][:n]}
    )


def test_close_uses_window_returns_sample_variance_and_timestamp_index():
    frame = bars()
    result = historical_volatility(frame, window=2, as_of=frame.timestamp.iloc[-1])
    expected = [np.nan, np.nan] + [
        stdev([log(frame.close.iloc[j] / frame.close.iloc[j - 1]) for j in (i - 1, i)]) * sqrt(252)
        for i in range(2, len(frame))
    ]
    np.testing.assert_allclose(result, expected)
    pd.testing.assert_index_equal(result.index, pd.DatetimeIndex(frame.timestamp))
    assert result.name == "historical_volatility"


@pytest.mark.parametrize("method", ["parkinson", "garman_klass", "rogers_satchell"])
def test_range_formulas_average_bar_contributions_not_returns(method):
    frame = bars(3).assign(open=[101, 104, 102], high=[115, 118, 111], low=[95, 97, 90])
    contributions = []
    for row in frame.itertuples():
        if method == "parkinson":
            value = log(row.high / row.low) ** 2 / (4 * log(2))
        elif method == "garman_klass":
            value = (
                0.5 * log(row.high / row.low) ** 2
                - (2 * log(2) - 1) * log(row.close / row.open) ** 2
            )
        else:
            value = log(row.high / row.open) * log(row.high / row.close) + log(
                row.low / row.open
            ) * log(row.low / row.close)
        contributions.append(value)
    result = historical_volatility(frame, window=2, method=method, as_of=frame.timestamp.iloc[-1])
    expected = [np.nan] + [sqrt(252 * sum(contributions[i - 1 : i + 1]) / 2) for i in (1, 2)]
    np.testing.assert_allclose(result, expected, rtol=1e-12)


@pytest.mark.parametrize(
    "change",
    [
        "missing_timestamp",
        "missing_available_at",
        "duplicate_columns",
        "duplicate",
        "unsorted",
        "naive_timestamp",
        "naive_available_at",
        "nat",
        "string_timestamp",
        "early_available",
        "bad_future_price",
        "missing_price",
        "bool_price",
        "str_price",
        "infinite_price",
        "zero_price",
        "negative_price",
        "multi_symbol",
        "null_symbol",
        "bad_ohlc",
    ],
)
def test_original_envelope_rejected_even_in_unused_tail(change):
    frame = bars().assign(symbol="S")
    if change.startswith("missing_") and change != "missing_price":
        frame = frame.drop(columns=[change.removeprefix("missing_")])
    elif change == "duplicate_columns":
        frame = pd.concat([frame, frame[["close"]]], axis=1)
    elif change == "duplicate":
        frame.loc[4, "timestamp"] = frame.timestamp.iloc[3]
    elif change == "unsorted":
        frame = frame.iloc[::-1]
    elif change.startswith("naive_"):
        column = change.removeprefix("naive_")
        frame[column] = frame[column].dt.tz_localize(None)
    elif change == "nat":
        frame.loc[4, "timestamp"] = pd.NaT
    elif change == "string_timestamp":
        frame["timestamp"] = frame.timestamp.astype(str)
    elif change == "early_available":
        frame.loc[4, "available_at"] -= pd.Timedelta(seconds=1)
    elif change in {"multi_symbol", "null_symbol"}:
        frame.loc[4, "symbol"] = "OTHER" if change == "multi_symbol" else None
    elif change == "bad_ohlc":
        frame = frame.assign(open=100.0, high=120.0, low=90.0)
        frame.loc[4, "high"] = 99.0
    else:
        value = {
            "bad_future_price": np.nan,
            "missing_price": None,
            "bool_price": True,
            "str_price": "105",
            "infinite_price": np.inf,
            "zero_price": 0,
            "negative_price": -1,
        }[change]
        frame["close"] = frame.close.astype(object)
        frame.loc[4, "close"] = value
    with pytest.raises(ValueError):
        historical_volatility(frame, window=2, as_of=datetime(2025, 1, 3, tzinfo=UTC))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"window": True},
        {"window": 1},
        {"window": 2.0},
        {"window": 0},
        {"periods_per_year": True},
        {"periods_per_year": 0},
        {"periods_per_year": np.inf},
        {"periods_per_year": np.nan},
        {"periods_per_year": "252"},
        {"method": "GK"},
        {"method": True},
        {"as_of": datetime(2025, 1, 3)},
        {"as_of": pd.NaT},
        {"as_of": "2025-01-03Z"},
        {"max_age_seconds": True},
        {"max_age_seconds": -1},
        {"max_age_seconds": np.nan},
        {"max_age_seconds": np.inf},
    ],
)
def test_parameters_fail_closed(kwargs):
    params = {"window": 2, "as_of": datetime(2025, 1, 5, tzinfo=UTC)} | kwargs
    with pytest.raises(ValueError):
        historical_volatility(bars(), **params)


@pytest.mark.parametrize(
    "method,required",
    [
        ("close", "close"),
        ("parkinson", "high"),
        ("parkinson", "low"),
        ("garman_klass", "open"),
        ("rogers_satchell", "close"),
    ],
)
def test_method_requires_its_price_columns(method, required):
    frame = bars().assign(open=100.0, high=120.0, low=90.0).drop(columns=required)
    with pytest.raises(ValueError):
        historical_volatility(frame, method=method, as_of=frame.timestamp.iloc[-1])


@pytest.mark.parametrize("method", ["close", "parkinson", "garman_klass", "rogers_satchell"])
def test_pit_filters_both_times_before_rolling_and_future_changes_are_irrelevant(method):
    frame = bars().assign(open=100.0, high=120.0, low=90.0)
    cutoff = frame.timestamp.iloc[3]
    frame.loc[1, "available_at"] = frame.timestamp.iloc[4]
    original = frame.copy(deep=True)
    result = historical_volatility(frame, method=method, window=2, as_of=cutoff)
    eligible = frame.iloc[[0, 2, 3]]
    expected = historical_volatility(eligible, method=method, window=2, as_of=cutoff)
    pd.testing.assert_series_equal(result, expected)
    pd.testing.assert_frame_equal(frame, original)
    frame.loc[[1, 4], ["open", "high", "low", "close"]] = [500.0, 600.0, 400.0, 550.0]
    pd.testing.assert_series_equal(
        historical_volatility(frame, method=method, window=2, as_of=cutoff), result
    )


def test_staleness_uses_latest_eligible_observation_not_knowledge_time():
    frame = bars(3)
    cutoff = frame.timestamp.iloc[-1] + pd.Timedelta(seconds=10)
    frame.loc[2, "available_at"] = cutoff
    historical_volatility(frame, as_of=cutoff, max_age_seconds=10)
    with pytest.raises(ValueError, match="stale"):
        historical_volatility(frame, as_of=cutoff, max_age_seconds=9.9)
    with pytest.raises(ValueError, match="eligible"):
        historical_volatility(
            frame, as_of=frame.timestamp.iloc[0] - pd.Timedelta(days=1), max_age_seconds=10
        )


def test_empty_selection_and_empty_valid_frame_produce_empty_utc_series():
    frame = bars()
    cutoff = frame.timestamp.iloc[0] - pd.Timedelta(days=1)
    for candidate in (frame, frame.iloc[:0]):
        result = historical_volatility(candidate, as_of=cutoff)
        assert result.empty
        assert result.index.tz == UTC
        assert result.dtype == float


def test_dst_fold_knowledge_is_compared_as_absolute_utc_instants():
    from zoneinfo import ZoneInfo

    zone = ZoneInfo("America/New_York")
    first = datetime(2025, 11, 2, 1, 15, tzinfo=zone, fold=0)
    cutoff = datetime(2025, 11, 2, 1, 30, tzinfo=zone, fold=0)
    later = datetime(2025, 11, 2, 1, 15, tzinfo=zone, fold=1)
    frame = pd.DataFrame(
        {"timestamp": [first, later], "available_at": [first, later], "close": [100.0, 101.0]}
    )
    result = historical_volatility(frame, window=2, as_of=cutoff)
    assert list(result.index) == [pd.Timestamp(first).tz_convert("UTC")]
    frame.loc[0, "available_at"] = later
    assert historical_volatility(frame, as_of=cutoff).empty


def test_dst_fold_reversed_absolute_chronology_is_rejected():
    from zoneinfo import ZoneInfo

    zone = ZoneInfo("America/New_York")
    times = [
        datetime(2025, 11, 2, 1, 15, tzinfo=zone, fold=1),
        datetime(2025, 11, 2, 1, 30, tzinfo=zone, fold=0),
    ]
    frame = pd.DataFrame({"timestamp": times, "available_at": times, "close": [100.0, 101.0]})
    with pytest.raises(ValueError, match="chronological"):
        historical_volatility(frame, as_of=datetime(2025, 11, 3, tzinfo=UTC))


@pytest.mark.parametrize("method", ["close", "parkinson", "garman_klass", "rogers_satchell"])
def test_seeded_synthetic_gbm_estimate_is_approximately_input_volatility(method):
    rng = np.random.default_rng(4312)
    sigma, n, steps = 0.3, 1500, 512
    increments = rng.normal(
        -0.5 * sigma**2 / (252 * steps), sigma / sqrt(252 * steps), size=(n, steps)
    )
    paths = np.concatenate([np.zeros((n, 1)), increments.cumsum(axis=1)], axis=1)
    opening = np.concatenate([[log(100)], log(100) + np.cumsum(paths[:-1, -1])])
    paths += opening[:, None]
    times = pd.bdate_range("2015-01-01", periods=n, tz="UTC")
    frame = pd.DataFrame(
        {
            "timestamp": times,
            "available_at": times,
            "open": np.exp(paths[:, 0]),
            "close": np.exp(paths[:, -1]),
            "high": np.exp(paths.max(axis=1)),
            "low": np.exp(paths.min(axis=1)),
        }
    )
    result = historical_volatility(frame, window=n - 1, method=method, as_of=times[-1])
    assert result.iloc[-1] == pytest.approx(sigma, rel=0.12)


@pytest.mark.parametrize(
    "method,warmup", [("close", 2), ("parkinson", 1), ("garman_klass", 1), ("rogers_satchell", 1)]
)
def test_warmup_constant_prices_remain_nan_then_zero_not_invented_positive(method, warmup):
    frame = bars().assign(open=100.0, high=100.0, low=100.0, close=100.0)
    result = historical_volatility(frame, window=2, method=method, as_of=frame.timestamp.iloc[-1])
    assert result.iloc[:warmup].isna().all()
    assert (result.iloc[warmup:] == 0).all()


def test_parkinson_needs_only_high_low_and_does_not_fill_calendar_gaps():
    frame = bars(3).assign(high=110.0, low=90.0).drop(columns="close")
    frame.loc[2, ["timestamp", "available_at"]] += pd.Timedelta(days=3)
    result = historical_volatility(
        frame, window=2, method="parkinson", as_of=frame.timestamp.iloc[-1]
    )
    assert len(result) == 3
    assert np.isnan(result.iloc[0])
    assert result.iloc[-1] == pytest.approx(sqrt(252 / (4 * log(2))) * log(110 / 90))


def test_negative_estimate_guard_refuses_material_negative_and_nonfinite():
    from quantum.research.options.historical_volatility import _nonnegative_variance

    for values in ([-1e-6], [np.inf], [np.nan]):
        with pytest.raises(ValueError, match="variance"):
            _nonnegative_variance(pd.Series(values), pd.Series([1.0]))
    result = _nonnegative_variance(pd.Series([-1e-16, 0.0, 1e-20]), pd.Series([1.0, 0.0, 1e-20]))
    np.testing.assert_array_equal(result, [0.0, 0.0, 1e-20])


def test_extreme_finite_prices_do_not_overflow_ratio_computation():
    frame = bars(3).assign(open=1.0, close=1.0, high=1e300, low=1e-300)
    result = historical_volatility(
        frame, method="parkinson", window=2, as_of=frame.timestamp.iloc[-1]
    )
    assert np.isfinite(result.iloc[-1])


def test_close_preserves_adjacent_float_price_returns_at_large_scale():
    base = 1e200
    values = [base, np.nextafter(base, np.inf), base]
    frame = bars(3).assign(close=values)
    returns = [(values[i] - values[i - 1]) / values[i - 1] for i in (1, 2)]
    expected = stdev(returns) * sqrt(252)
    result = historical_volatility(frame, window=2, as_of=frame.timestamp.iloc[-1])
    assert result.iloc[-1] == pytest.approx(expected, rel=1e-12, abs=0)
