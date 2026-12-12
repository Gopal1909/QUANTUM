"""Unit tests for ML target and label generation."""

import numpy as np
import pandas as pd
import pytest

from quantum.ml.data.labels import (
    make_forward_direction,
    make_forward_returns,
    make_forward_volatility,
)


def make_test_prices(n=25):
    times = pd.date_range("2026-01-01", periods=n, freq="D", tz="UTC")
    # Monotonically increasing price series for easy exact assertions
    prices = pd.Series(np.linspace(100.0, 150.0, n), index=times, name="close")
    return prices


def test_make_forward_returns_masks_trailing_horizon():
    prices = make_test_prices(25)
    horizons = [1, 5, 10]
    df = make_forward_returns(prices, horizons=horizons)

    assert list(df.columns) == ["fwd_ret_1", "fwd_ret_5", "fwd_ret_10"]
    # Check exact calculation for horizon=1: ln(P_{t+1} / P_t)
    expected_ret_1 = np.log(prices.iloc[1] / prices.iloc[0])
    assert df["fwd_ret_1"].iloc[0] == pytest.approx(expected_ret_1)

    # Trailing horizons must be NaN
    assert pd.notna(df["fwd_ret_1"].iloc[-2])
    assert pd.isna(df["fwd_ret_1"].iloc[-1])

    assert pd.notna(df["fwd_ret_5"].iloc[-6])
    assert pd.isna(df["fwd_ret_5"].iloc[-5:]).all()

    assert pd.notna(df["fwd_ret_10"].iloc[-11])
    assert pd.isna(df["fwd_ret_10"].iloc[-10:]).all()

    assert df.attrs.get("target_label") is True


def test_make_forward_direction_supports_binary_and_ternary_deadband():
    times = pd.date_range("2026-01-01", periods=5, freq="D", tz="UTC")
    # +10%, -5%, 0%, +1%
    prices = pd.Series([100.0, 110.0, 104.5, 104.5, 105.545], index=times)

    binary = make_forward_direction(prices, horizon=1, deadband=0.0)
    # Signs of 1-step returns: +10% -> 1, -5% -> 0, 0% -> 0, +1% -> 1, last is NaN
    assert binary["dir_1"].iloc[0] == 1
    assert binary["dir_1"].iloc[1] == 0
    assert binary["dir_1"].iloc[2] == 0
    assert binary["dir_1"].iloc[3] == 1
    assert pd.isna(binary["dir_1"].iloc[4])

    ternary = make_forward_direction(prices, horizon=1, deadband=0.02)
    # Deadband threshold: > +2% -> 1, < -2% -> -1, otherwise 0
    assert ternary["dir_1"].iloc[0] == 1
    assert ternary["dir_1"].iloc[1] == -1
    assert ternary["dir_1"].iloc[2] == 0
    assert ternary["dir_1"].iloc[3] == 0
    assert pd.isna(ternary["dir_1"].iloc[4])


def test_make_forward_volatility_calculates_future_sample_std():
    prices = make_test_prices(20)
    df = make_forward_volatility(prices, horizon=5, periods_per_year=252)

    assert "fwd_vol_5" in df.columns
    assert pd.notna(df["fwd_vol_5"].iloc[0])
    assert pd.isna(df["fwd_vol_5"].iloc[-5:]).all()
    assert (df["fwd_vol_5"].dropna() >= 0).all()
