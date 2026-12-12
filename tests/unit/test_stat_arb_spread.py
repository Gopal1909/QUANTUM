import numpy as np
import pandas as pd
import pytest


def make_series(values, name="close"):
    dates = pd.date_range("2024-01-01", periods=len(values), freq="D", tz="Asia/Kolkata")
    return pd.Series(values, index=dates, name=name)


def test_estimate_hedge_ratio_ols_and_log():
    from quantum.strategies.stat_arb.spread import estimate_hedge_ratio

    rng = np.random.default_rng(42)
    x = 100.0 + np.cumsum(rng.normal(0, 1, 100))
    # y = 1.5 * x + 5 + noise
    y = 1.5 * x + 5.0 + rng.normal(0, 0.5, 100)

    s_x = make_series(x)
    s_y = make_series(y)

    beta, alpha = estimate_hedge_ratio(s_y, s_x, method="ols")
    assert beta == pytest.approx(1.5, abs=0.1)
    assert alpha == pytest.approx(5.0, abs=1.0)

    # Log OLS
    beta_log, alpha_log = estimate_hedge_ratio(s_y, s_x, method="log_ols")
    assert np.isfinite(beta_log)
    assert np.isfinite(alpha_log)


def test_calculate_spread_and_zscore():
    from quantum.strategies.stat_arb.spread import calculate_spread, calculate_zscore

    s_y = make_series([100.0, 102.0, 104.0, 103.0, 105.0])
    s_x = make_series([50.0, 51.0, 52.0, 51.5, 52.5])

    # Spread = y - 2.0 * x
    spread = calculate_spread(s_y, s_x, hedge_ratio=2.0)
    assert spread.tolist() == pytest.approx([0.0, 0.0, 0.0, 0.0, 0.0])

    # Spread with varying values
    s_y2 = make_series([100.0, 105.0, 95.0, 102.0, 98.0])
    s_x2 = make_series([50.0, 50.0, 50.0, 50.0, 50.0])
    spread2 = calculate_spread(s_y2, s_x2, hedge_ratio=1.0)
    z = calculate_zscore(spread2, lookback=3)
    # First 2 should be NaN
    assert z.iloc[:2].isna().all()
    assert np.isfinite(z.iloc[2:]).all()


def test_estimate_half_life():
    from quantum.strategies.stat_arb.spread import estimate_half_life

    # Mean reverting series: OU process: dx = -theta * (x - mu) * dt + sigma * dW
    # Discrete AR(1): x_t = phi * x_{t-1} + e_t, where phi = 1 - theta * dt
    # If phi = 0.8, half-life is -ln(2)/ln(0.8) ~= 3.1
    rng = np.random.default_rng(42)
    n = 500
    x = np.zeros(n)
    for t in range(1, n):
        x[t] = 0.8 * x[t - 1] + rng.normal(0, 1)

    s = make_series(x)
    hl = estimate_half_life(s)
    assert 2.0 <= hl <= 5.0

    # Explosive/divergent series (non-mean reverting) should raise ValueError
    divergent = make_series(10.0 * np.exp(0.02 * np.arange(100)))
    with pytest.raises(ValueError, match="non-mean-reverting|divergent|unit root"):
        estimate_half_life(divergent)

    # Constant spread should raise ValueError
    constant = make_series([10.0] * 50)
    with pytest.raises(ValueError, match="zero variance"):
        estimate_half_life(constant)


def test_rolling_hedge_ratio_causality():
    from quantum.strategies.stat_arb.spread import rolling_hedge_ratio

    rng = np.random.default_rng(42)
    x = 100.0 + np.cumsum(rng.normal(0, 1, 50))
    y = 2.0 * x + rng.normal(0, 0.2, 50)
    s_x = make_series(x)
    s_y = make_series(y)

    r_beta = rolling_hedge_ratio(s_y, s_x, window=20)
    assert r_beta.iloc[:19].isna().all()
    assert r_beta.iloc[19:].notna().all()
    assert r_beta.iloc[19] == pytest.approx(2.0, abs=0.2)

    # Future perturbation test: changing future y should not affect past hedge ratio
    y_perturbed = y.copy()
    y_perturbed[40:] += 100.0
    s_y_pert = make_series(y_perturbed)
    r_beta_pert = rolling_hedge_ratio(s_y_pert, s_x, window=20)
    pd.testing.assert_series_equal(r_beta.iloc[:40], r_beta_pert.iloc[:40])


def test_spread_input_validation_and_edge_cases():
    from quantum.strategies.stat_arb.spread import (
        calculate_spread,
        calculate_zscore,
        estimate_half_life,
        estimate_hedge_ratio,
    )

    s_y = make_series([100.0, 101.0, 102.0])
    s_x_const = make_series([50.0, 50.0, 50.0])

    # Zero variance in x should raise ValueError in estimate_hedge_ratio
    with pytest.raises(ValueError, match="zero variance"):
        estimate_hedge_ratio(s_y, s_x_const, method="ols")

    # Negative values with log_ols should raise ValueError
    s_neg = make_series([-10.0, 100.0, 105.0])
    with pytest.raises(ValueError, match="strictly positive"):
        estimate_hedge_ratio(s_neg, s_y, method="log_ols")

    # NaN in series
    s_nan = make_series([100.0, np.nan, 102.0])
    with pytest.raises(ValueError, match="NaN|missing"):
        calculate_spread(s_nan, s_y, hedge_ratio=1.0)

    # Invalid hedge_ratio (non-finite or boolean)
    with pytest.raises(ValueError, match="finite"):
        calculate_spread(s_y, s_y, hedge_ratio=True)
    with pytest.raises(ValueError, match="finite"):
        calculate_spread(s_y, s_y, hedge_ratio=float("nan"))

    # Invalid lookback for zscore
    with pytest.raises(ValueError, match="lookback"):
        calculate_zscore(s_y, lookback=1)
    with pytest.raises(ValueError, match="lookback"):
        calculate_zscore(s_y, lookback=True)

    # Half life on short series
    with pytest.raises(ValueError, match="At least 10 observations"):
        estimate_half_life(make_series([1.0, 2.0, 3.0]))
