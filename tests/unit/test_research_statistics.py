"""Deterministic synthetic research samples; no profitability evidence."""

import json
from inspect import signature

import numpy as np
import pandas as pd
import pytest
from scipy import stats
from statsmodels.tsa.stattools import adfuller, coint


def prices(values):
    return pd.Series(
        values, index=pd.date_range("2024-01-01", periods=len(values), tz="Asia/Kolkata")
    )


def test_return_summary_matches_explicit_sample_moments():
    from quantum.research.statistics import return_summary

    sample = prices([100.0, 103.0, 101.0, 108.0, 106.0, 112.0])
    returns = sample.to_numpy()[1:] / sample.to_numpy()[:-1] - 1.0
    result = return_summary(sample, periods_per_year=12)

    assert result == pytest.approx(
        {
            "count": 5,
            "total_return": 0.12,
            "annualized_volatility": np.std(returns, ddof=1) * np.sqrt(12),
            "skew": stats.skew(returns, bias=False),
            "excess_kurtosis": stats.kurtosis(returns, fisher=True, bias=False),
        }
    )
    assert type(result["count"]) is int
    assert all(type(value) is float for key, value in result.items() if key != "count")
    json.dumps(result, allow_nan=False)


def test_return_summary_refuses_invalid_or_undefined_samples():
    from quantum.research.statistics import return_summary

    valid = prices([100.0, 103.0, 101.0, 108.0, 106.0, 112.0])
    invalid = [
        [100, 101, 102, 103, 104],
        prices([100, 101, 102, 103]),
        prices([100.0] * 6),
        prices([100.0, 103.0, np.nan, 108.0, 106.0, 112.0]),
        prices([100.0, 103.0, np.inf, 108.0, 106.0, 112.0]),
        prices([100.0, 103.0, 0.0, 108.0, 106.0, 112.0]),
        valid.astype(str),
        valid.astype(bool),
        valid.astype(complex),
        valid.iloc[::-1],
        valid.set_axis(valid.index.tz_localize(None)),
        valid.set_axis([valid.index[0]] * len(valid)),
    ]
    for sample in invalid:
        with pytest.raises(ValueError, match="prices|sample|returns"):
            return_summary(sample)


def test_return_summary_refuses_invalid_annualization_and_numeric_overflow():
    from quantum.research.statistics import return_summary

    sample = prices([100.0, 103.0, 101.0, 108.0, 106.0, 112.0])
    for periods in [0, -1, True, 1.5, np.nan, np.inf, "252"]:
        with pytest.raises(ValueError, match="periods_per_year"):
            return_summary(sample, periods_per_year=periods)
    with pytest.raises(ValueError, match="finite|numer|stable"):
        return_summary(prices([1e-300, 1e300, 1.0, 2.0, 3.0, 4.0]))


def test_autocorrelation_matches_pairwise_pearson_without_discarding_rows():
    from quantum.research.statistics import autocorrelation

    sample = prices([0.03, -0.02, 0.04, 0.01, -0.03, 0.02, -0.01, 0.05])
    result = autocorrelation(sample, lags=3)
    assert result["count"] == len(sample)
    assert result["lags"] == pytest.approx(
        {
            str(lag): np.corrcoef(sample.to_numpy()[:-lag], sample.to_numpy()[lag:])[0, 1]
            for lag in range(1, 4)
        }
    )
    json.dumps(result, allow_nan=False)


def test_autocorrelation_refuses_missing_small_and_constant_lag_samples():
    from quantum.research.statistics import autocorrelation

    sample = prices([0.03, -0.02, 0.04, 0.01, -0.03, 0.02, -0.01, 0.05])
    for lag in [0, -1, True, 1.5, 7]:
        with pytest.raises(ValueError, match="lags|observations"):
            autocorrelation(sample, lags=lag)
    for invalid in [
        sample.mask(sample.index == sample.index[2]),
        prices([1.0] * 8),
        prices([1.0, 1.0, 1.0, 2.0]),
    ]:
        with pytest.raises(ValueError, match="returns|lag"):
            autocorrelation(invalid, lags=1)


def test_stationarity_matches_explicit_adf_on_seeded_stationary_prices():
    from quantum.research.statistics import stationarity

    sample = prices(100 + np.random.default_rng(31).normal(size=160))
    options = {"result_object": False} if "result_object" in signature(adfuller).parameters else {}
    expected = adfuller(sample.to_numpy(), regression="c", autolag="AIC", **options)
    result = stationarity(sample)
    assert result == pytest.approx({"count": 160, "statistic": expected[0], "pvalue": expected[1]})
    assert result["pvalue"] < 0.01
    json.dumps(result, allow_nan=False)


def test_stationarity_refuses_short_missing_or_degenerate_prices():
    from quantum.research.statistics import stationarity

    for sample in [
        prices([100.0] * 30),
        prices([100.0, 102.0, 99.0]),
        prices([100.0, np.nan] * 30),
        prices(100 + np.arange(50)),
    ]:
        with pytest.raises(ValueError, match="prices|stationarity"):
            stationarity(sample)


def test_cointegration_requires_exact_causal_alignment_and_matches_reference():
    from quantum.research.statistics import cointegration

    rng = np.random.default_rng(18)
    left = prices(200 + np.cumsum(rng.normal(size=180)))
    right = 2 * left + rng.normal(scale=0.2, size=180)
    options = {"return_results": False} if "return_results" in signature(coint).parameters else {}
    reference = coint(left, right, trend="c", autolag="aic", **options)
    result = cointegration(left, right)
    assert result["statistic"] == pytest.approx(reference[0])
    assert result["pvalue"] == pytest.approx(reference[1])
    with pytest.raises(ValueError, match="align"):
        cointegration(left, right.iloc[1:])
    with pytest.raises(ValueError, match="constant|stable|collinear"):
        cointegration(left, 2 * left)
