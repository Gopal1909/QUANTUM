"""Causal descriptive volatility labels, not forecasts or trading signals."""

import numpy as np
import pandas as pd
import pytest

from quantum.research.options.regimes import volatility_regimes


@pytest.mark.parametrize("value", [True, np.bool_(False), np.inf, -np.inf, -0.1, "0.2", 1j, None])
def test_rejects_invalid_estimates(value):
    estimates = pd.Series([0.1, 0.2, value], index=series([0, 0, 0]).index, dtype=object)
    with pytest.raises(ValueError, match="volatility"):
        volatility_regimes(estimates, lookback=2, min_periods=2)


def test_requires_series():
    with pytest.raises(ValueError, match="Series"):
        volatility_regimes([0.1, 0.2])


@pytest.mark.parametrize(
    "kwargs",
    [
        {"lookback": True},
        {"lookback": 2.0},
        {"lookback": 1},
        {"min_periods": True},
        {"min_periods": 2.0},
        {"min_periods": 1},
        {"lookback": 2, "min_periods": 3},
        {"low_quantile": True},
        {"high_quantile": False},
        {"low_quantile": float("nan")},
        {"high_quantile": float("inf")},
        {"low_quantile": 0},
        {"high_quantile": 1},
        {"low_quantile": 0.8, "high_quantile": 0.7},
        {"low_quantile": 0.5, "high_quantile": 0.5},
        {"low_quantile": "0.25"},
        {"lookback": 100_001},
    ],
)
def test_rejects_invalid_parameters(kwargs):
    with pytest.raises(ValueError, match="lookback|min_periods|quantile"):
        volatility_regimes(series([0.1, 0.2]), **kwargs)


@pytest.mark.parametrize(
    "index",
    [
        pd.RangeIndex(3),
        pd.date_range("2024-01-01", periods=3),
        pd.DatetimeIndex(["2024-01-01", "2024-01-01", "2024-01-02"], tz="UTC"),
        pd.DatetimeIndex(["2024-01-02", "2024-01-01", "2024-01-03"], tz="UTC"),
        pd.DatetimeIndex([pd.Timestamp("2024-01-01", tz="UTC"), pd.NaT, pd.NaT]),
        pd.Index(["2024-01-01T00:00:00Z"] * 3),
    ],
)
def test_rejects_invalid_index(index):
    with pytest.raises(ValueError, match="index"):
        volatility_regimes(pd.Series([0.1, 0.2, 0.3], index=index))


def test_dst_folds_are_distinct_absolute_instants_normalized_to_utc():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    zone = ZoneInfo("America/New_York")
    index = pd.DatetimeIndex(
        [
            datetime(2024, 11, 3, 1, 30, tzinfo=zone, fold=0),
            datetime(2024, 11, 3, 1, 30, tzinfo=zone, fold=1),
            datetime(2024, 11, 3, 2, 30, tzinfo=zone),
        ],
        name="timestamp",
    )
    estimates = pd.Series([0.1, 0.2, 0.3], index=index)
    result = volatility_regimes(estimates, lookback=2, min_periods=2)
    pd.testing.assert_index_equal(result.index, index.tz_convert("UTC"))
    assert result.regime.iloc[-1] == "HIGH"
    with pytest.raises(ValueError, match="index"):
        volatility_regimes(estimates.iloc[[1, 0, 2]])


def test_refuses_excessive_rows_before_rolling_work():
    estimates = pd.Series(
        0.1, index=pd.date_range("2024-01-01", periods=1_000_001, freq="s", tz="UTC")
    )
    with pytest.raises(ValueError, match="rows"):
        volatility_regimes(estimates)


def test_missing_estimates_are_not_filled_and_interior_gaps_taint_prior_window():
    estimates = series([np.nan, 1.0, 2.0, np.nan, 3.0, 4.0, 5.0, 6.0])
    result = volatility_regimes(estimates, lookback=3, min_periods=2)
    assert result.regime.tolist() == [
        "UNAVAILABLE",
        "UNAVAILABLE",
        "UNAVAILABLE",
        "UNAVAILABLE",
        "UNAVAILABLE",
        "UNAVAILABLE",
        "UNAVAILABLE",
        "HIGH",
    ]
    assert result.volatility.isna().tolist() == estimates.isna().tolist()
    assert result.loc[estimates.index[4:7], ["low_threshold", "high_threshold"]].isna().all().all()
    # Leading warmup does not taint a window containing enough real observations.
    warmup = volatility_regimes(series([np.nan, 1.0, 2.0, 3.0]), lookback=3, min_periods=2)
    assert warmup.regime.iloc[-1] == "HIGH"


def test_discloses_causality_boundary_and_research_limitations():
    result = volatility_regimes(series([0.1, 0.2, 0.3]), lookback=2, min_periods=2)
    assert result.attrs["point_in_time_requirement"] == (
        "Input estimates must be point-in-time or knowledge-time replayed; "
        "an as-of historical_volatility snapshot is not a decision-time data boundary."
    )
    assert result.attrs["research_only"] is True
    assert "prediction" in result.attrs["limitations"]
    assert "profitability" in result.attrs["limitations"]


def test_future_perturbations_and_prefixes_preserve_past_results():
    estimates = series([np.nan, 0.1, 0.3, 0.2, 0.5, np.nan, 0.0, 0.7, 0.1, 0.4])
    original = estimates.copy(deep=True)
    kwargs = {"lookback": 3, "min_periods": 2, "low_quantile": 0.2, "high_quantile": 0.8}
    full = volatility_regimes(estimates, **kwargs)
    for stop in range(1, len(estimates) + 1):
        pd.testing.assert_frame_equal(
            volatility_regimes(estimates.iloc[:stop], **kwargs), full.iloc[:stop]
        )
        changed = estimates.copy()
        changed.iloc[stop:] = 1e100
        pd.testing.assert_frame_equal(
            volatility_regimes(changed, **kwargs).iloc[:stop], full.iloc[:stop]
        )
    pd.testing.assert_series_equal(estimates, original)


@pytest.mark.parametrize("values", [[0.0] * 5, [0.2] * 5, [np.nan] * 5, []])
def test_zero_constant_all_missing_and_empty(values):
    result = volatility_regimes(series(values), lookback=2, min_periods=2)
    if values and not np.isnan(values[0]):
        assert result.regime.tolist() == [
            "UNAVAILABLE",
            "UNAVAILABLE",
            "NORMAL",
            "NORMAL",
            "NORMAL",
        ]
        assert (result.low_threshold.iloc[2:] == values[0]).all()
        assert (result.high_threshold.iloc[2:] == values[0]).all()
    else:
        assert (result.regime == "UNAVAILABLE").all()
        assert result.low_threshold.isna().all()


@pytest.mark.parametrize("value", [1.5, 2.5])
def test_threshold_equality_is_normal(value):
    result = volatility_regimes(series([1.0, 3.0, value]), lookback=2, min_periods=2)
    assert result.regime.iloc[-1] == "NORMAL"


def test_defaults_require_twenty_prior_estimates():
    result = volatility_regimes(series([0.2] * 22))
    assert (result.regime.iloc[:20] == "UNAVAILABLE").all()
    assert (result.regime.iloc[20:] == "NORMAL").all()


def series(values):
    return pd.Series(values, index=pd.date_range("2024-01-01", periods=len(values), tz="UTC"))


def test_thresholds_use_only_prior_trailing_observations():
    from quantum.research.options.regimes import volatility_regimes

    estimates = series([1.0, 3.0, 100.0, 0.0, 4.0])
    result = volatility_regimes(estimates, lookback=2, min_periods=2)
    assert list(result) == ["volatility", "low_threshold", "high_threshold", "regime"]
    pd.testing.assert_series_equal(result.volatility, estimates.rename("volatility"))
    assert result.low_threshold.iloc[2] == 1.5
    assert result.high_threshold.iloc[2] == 2.5
    assert result.low_threshold.iloc[4] == 25.0
    assert result.regime.tolist() == ["UNAVAILABLE", "UNAVAILABLE", "HIGH", "LOW", "LOW"]
