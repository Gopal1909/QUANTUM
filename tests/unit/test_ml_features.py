"""Unit tests for causal feature generation and future-perturbation invariance."""

import numpy as np
import pandas as pd

from quantum.ml.features.builder import build_causal_features


def make_test_ohlcv(n=50):
    times = pd.date_range("2026-01-01 09:15:00", periods=n, freq="5min", tz="UTC")
    rng = np.random.default_rng(42)
    ret = rng.normal(0, 0.01, size=n)
    close = 100.0 * np.exp(np.cumsum(ret))
    high = close * (1.0 + rng.uniform(0.001, 0.005, size=n))
    low = close * (1.0 - rng.uniform(0.001, 0.005, size=n))
    open_ = (high + low) / 2.0
    volume = rng.uniform(1000, 5000, size=n)

    return pd.DataFrame(
        {
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        },
        index=times,
    )


def test_build_causal_features_extracts_expected_feature_set():
    df = make_test_ohlcv(50)
    features = build_causal_features(df)

    expected_cols = [
        "ret_1",
        "ret_5",
        "ret_10",
        "ret_20",
        "realized_vol_20",
        "parkinson_vol",
        "volume_ratio_20",
        "trend_strength",
    ]
    for col in expected_cols:
        assert col in features.columns

    # Warmup periods should have NaNs
    assert pd.isna(features["ret_20"].iloc[10])
    assert pd.notna(features["ret_20"].iloc[25])
    assert features.attrs.get("causal") is True


def test_future_perturbation_does_not_leak_into_prior_features():
    """Modifying future observations at t+1 must NOT change features at t."""
    df1 = make_test_ohlcv(40)
    df2 = df1.copy()

    # Drastically perturb row 30 onwards (e.g. massive market crash/spike)
    df2.iloc[30:, df2.columns.get_loc("close")] *= 5.0
    df2.iloc[30:, df2.columns.get_loc("high")] *= 6.0
    df2.iloc[30:, df2.columns.get_loc("low")] *= 4.0
    df2.iloc[30:, df2.columns.get_loc("volume")] *= 10.0

    feat1 = build_causal_features(df1)
    feat2 = build_causal_features(df2)

    # Rows 0 through 29 must be EXACTLY identical between feat1 and feat2
    pd.testing.assert_frame_equal(feat1.iloc[:30], feat2.iloc[:30])
