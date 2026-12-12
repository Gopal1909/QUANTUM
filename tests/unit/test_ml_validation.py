"""Unit tests for advanced ML validation, multiple testing controls, and DSR."""

import numpy as np
import pandas as pd

from quantum.ml.models.linear import RidgeLinearRegressor
from quantum.ml.training.pipeline import MLPipeline
from quantum.ml.validation.safeguards import (
    benjamini_hochberg,
    deflated_sharpe_ratio,
)
from quantum.ml.validation.walk_forward import walk_forward_evaluate


def test_benjamini_hochberg_controls_false_discovery_rate():
    # 5 true null p-values (uniform random), 2 strong significant p-values
    p_values = [0.001, 0.004, 0.25, 0.40, 0.60, 0.85, 0.95]
    rejected, adjusted_p = benjamini_hochberg(p_values, alpha=0.05)

    assert bool(rejected[0]) is True  # 0.001 < (1/7)*0.05 = 0.0071
    assert bool(rejected[1]) is True  # 0.004 < (2/7)*0.05 = 0.0143
    assert not any(rejected[2:])  # Nulls rejected = False
    assert (adjusted_p >= 0.0).all() and (adjusted_p <= 1.0).all()


def test_deflated_sharpe_ratio_penalizes_multiple_trials():
    # An observed Sharpe of 1.5 with 1 trial has high confidence
    dsr_1 = deflated_sharpe_ratio(observed_sr=1.5, n_trials=1, var_trials=0.2, t_periods=252)
    # The exact same observed Sharpe of 1.5 after testing 1,000 trials has much lower confidence
    dsr_1000 = deflated_sharpe_ratio(observed_sr=1.5, n_trials=1000, var_trials=0.2, t_periods=252)

    assert dsr_1 > 0.95
    assert dsr_1000 < dsr_1
    assert 0.0 <= dsr_1000 <= 1.0


def test_walk_forward_evaluate_runs_sequentially_without_leakage():
    times = pd.date_range("2026-01-01", periods=100, freq="D", tz="UTC")
    rng = np.random.default_rng(42)
    X = pd.DataFrame(rng.normal(0, 1, size=(100, 3)), index=times, columns=["f1", "f2", "f3"])
    y = pd.Series(X["f1"] * 2.0 + rng.normal(0, 0.5, size=100), index=times, name="target")

    pipeline = MLPipeline(estimator=RidgeLinearRegressor(alpha=1.0), scale=True)
    report = walk_forward_evaluate(
        pipeline=pipeline,
        features=X,
        labels=y,
        n_splits=3,
        test_size=15,
        train_size=40,
        expanding=True,
    )

    assert len(report["fold_metrics"]) == 3
    assert "mean_rmse" in report
    assert "mean_r2" in report
    assert report["mean_r2"] > 0.5
    assert len(report["predictions"]) == 45  # 3 * 15 out-of-sample predictions
