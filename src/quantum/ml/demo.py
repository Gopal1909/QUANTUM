"""Milestone 5E Reproducible Demonstration: Quantitative Machine Learning Research Pipeline."""

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from quantum.data.models import Provenance
from quantum.ml.data.datasets import MLDataset
from quantum.ml.data.labels import make_forward_returns
from quantum.ml.features.builder import build_causal_features
from quantum.ml.models.baselines import (
    HistoricalMeanRegressor,
    ZeroReturnRegressor,
)
from quantum.ml.models.linear import RidgeLinearRegressor
from quantum.ml.models.tree import RandomForestModel
from quantum.ml.monitoring.drift import detect_feature_drift
from quantum.ml.training.pipeline import MLPipeline
from quantum.ml.validation.safeguards import (
    benjamini_hochberg,
    deflated_sharpe_ratio,
)
from quantum.ml.validation.walk_forward import walk_forward_evaluate


def run_ml_demo(output_dir: Path, seed: int = 42) -> dict:
    """Execute end-to-end quantitative ML research demonstration and save artifacts."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    base_time = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)
    n_bars = 200

    # 1. Generate synthetic OHLCV price series with partially predictable signal
    times = pd.date_range(base_time, periods=n_bars, freq="5min", tz="UTC")
    avail = times + pd.Timedelta(seconds=1)

    # Autoregressive momentum + regime trend component with planted signal
    ret = np.zeros(n_bars)
    trend = 1.0
    for i in range(1, n_bars):
        if i % 40 == 0:
            trend *= -1.0
        ret[i] = 0.003 * trend + 0.3 * ret[i - 1] + rng.normal(0, 0.001)

    close_path = 100.0 * np.exp(np.cumsum(ret))
    high_path = close_path * (1.0 + rng.uniform(0.0005, 0.003, size=n_bars))
    low_path = close_path * (1.0 - rng.uniform(0.0005, 0.003, size=n_bars))
    open_path = (high_path + low_path) / 2.0
    volume_path = rng.uniform(1000, 5000, size=n_bars)

    df_ohlcv = pd.DataFrame(
        {
            "open": open_path,
            "high": high_path,
            "low": low_path,
            "close": close_path,
            "volume": volume_path,
        },
        index=times,
    )

    # 2. Causal Feature Engineering
    features = build_causal_features(df_ohlcv)

    # 3. Target Label Engineering: 5-bar forward return
    labels = make_forward_returns(df_ohlcv["close"], horizons=[5])

    prov = Provenance(
        source="synthetic_ml_pipeline_demo",
        license="research_only",
        retrieved_at=base_time,
        synthetic=True,
    )

    # Align clean rows (drop warmup NaNs and trailing target NaNs)
    valid_mask = features.notna().all(axis=1) & labels.notna().all(axis=1)
    clean_features = features.loc[valid_mask]
    clean_labels = labels.loc[valid_mask]
    clean_avail = avail[valid_mask]

    dataset = MLDataset(
        features=clean_features,
        labels=clean_labels,
        available_at=clean_avail,
        provenance=prov,
        dataset_id="DEMO:SYNTHETIC_ML_UNIVERSE",
    )

    # 4. Chronological Train/Test Split (70% train, 30% out-of-sample test)
    n_samples = dataset.n_samples
    split_idx = int(n_samples * 0.70)

    X_train, X_test = dataset.features.iloc[:split_idx], dataset.features.iloc[split_idx:]
    y_train, y_test = dataset.labels.iloc[:split_idx, 0], dataset.labels.iloc[split_idx:, 0]

    # 5. Baseline & Model Comparisons on Planted Signal
    pipe_zero = MLPipeline(estimator=ZeroReturnRegressor(), scale=False).fit(X_train, y_train)
    eval_zero = pipe_zero.evaluate(X_test, y_test)

    pipe_mean = MLPipeline(estimator=HistoricalMeanRegressor(), scale=False).fit(X_train, y_train)
    eval_mean = pipe_mean.evaluate(X_test, y_test)

    pipe_ridge = MLPipeline(estimator=RidgeLinearRegressor(alpha=10.0), scale=True).fit(
        X_train, y_train
    )
    eval_ridge = pipe_ridge.evaluate(X_test, y_test)

    pipe_rf = MLPipeline(
        estimator=RandomForestModel(n_estimators=30, max_depth=3, random_state=seed), scale=False
    ).fit(X_train, y_train)
    eval_rf = pipe_rf.evaluate(X_test, y_test)

    # 6. Negative Control Experiment: Pure Noise Dataset
    # Verify that model does NOT manufacture an edge on pure noise
    X_noise = rng.normal(0, 1, size=(n_samples, 6))
    y_noise = rng.normal(0, 0.01, size=n_samples)
    pipe_noise = MLPipeline(estimator=RidgeLinearRegressor(alpha=10.0), scale=True).fit(
        X_noise[:split_idx], y_noise[:split_idx]
    )
    eval_noise = pipe_noise.evaluate(X_noise[split_idx:], y_noise[split_idx:])

    # 7. Walk-Forward Cross Validation
    wf_report = walk_forward_evaluate(
        pipeline=MLPipeline(estimator=RidgeLinearRegressor(alpha=10.0), scale=True),
        features=clean_features,
        labels=clean_labels,
        n_splits=3,
        test_size=15,
        train_size=50,
        expanding=True,
    )

    # 8. Multiple-Testing Controls & Overfitting Safeguards
    # Simulated batch of 10 hypothesis tests (8 nulls, 2 true discoveries)
    p_values = [0.001, 0.005, 0.12, 0.28, 0.45, 0.60, 0.72, 0.81, 0.90, 0.95]
    rejected_fdr, adj_p = benjamini_hochberg(p_values, alpha=0.05)

    # Deflated Sharpe Ratio: observed Sharpe 1.4 after testing 250 trial configurations
    dsr_score = deflated_sharpe_ratio(
        observed_sr=1.4,
        n_trials=250,
        var_trials=0.15,
        t_periods=252,
    )

    # 9. Feature Drift Monitoring (Train vs Test)
    drift_report = detect_feature_drift(X_train, X_test, alpha=0.05)

    final_report = {
        "title": "QUANTUM Institutional Machine Learning Research Demonstration",
        "seed": seed,
        "synthetic": True,
        "evidence_class": "SYNTHETIC_ML_DEMONSTRATION",
        "live_execution": "UNAVAILABLE",
        "dataset_hash": dataset.content_hash,
        "n_samples": dataset.n_samples,
        "feature_count": dataset.n_features,
        "baseline_comparison": {
            "zero_return": eval_zero,
            "historical_mean": eval_mean,
            "ridge": eval_ridge,
            "random_forest": eval_rf,
        },
        "pure_noise_experiment": {
            "description": "Negative control with zero planted alpha to verify edge is not fabricated.",
            "rmse": eval_noise["rmse"],
            "r2": eval_noise["r2"],
            "directional_accuracy": eval_noise["directional_accuracy"],
        },
        "walk_forward_validation": {
            "n_splits": wf_report["n_splits"],
            "mean_rmse": wf_report["mean_rmse"],
            "mean_r2": wf_report["mean_r2"],
            "mean_directional_accuracy": wf_report["mean_directional_accuracy"],
        },
        "multiple_testing": {
            "fdr_significant_count": int(np.sum(rejected_fdr)),
            "deflated_sharpe_ratio": dsr_score,
            "num_trials_penalized": 250,
        },
        "drift_monitoring": {
            "drift_detected": drift_report["drift_detected"],
            "drifting_count": drift_report["drifting_count"],
        },
        "limitations": [
            "All market data, predictions, and features are synthetic research simulations.",
            "Historical or simulated statistical predictability does not guarantee real trading profitability.",
            "Live execution is structurally UNAVAILABLE.",
        ],
    }

    # Persist summary JSON
    summary_file = output_dir / "ml_demo_summary.json"
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump(final_report, f, indent=2, default=str)

    return final_report
