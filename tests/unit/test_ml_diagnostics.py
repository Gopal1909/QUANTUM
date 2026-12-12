"""Unit tests for ML feature selection, regime classification, and drift detection."""

import numpy as np
import pandas as pd

from quantum.ml.features.selection import select_k_best_correlation
from quantum.ml.models.regime import RegimeClassificationModel
from quantum.ml.monitoring.drift import detect_feature_drift


def test_select_k_best_correlation_identifies_top_predictive_features():
    rng = np.random.default_rng(42)
    n = 100
    X = pd.DataFrame(
        {
            "noise_1": rng.normal(0, 1, n),
            "signal_strong": rng.normal(0, 1, n),
            "noise_2": rng.normal(0, 1, n),
            "signal_moderate": rng.normal(0, 1, n),
            "noise_3": rng.normal(0, 1, n),
        }
    )
    y = X["signal_strong"] * 3.0 + X["signal_moderate"] * 1.5 + rng.normal(0, 0.2, n)

    selected = select_k_best_correlation(X, y, k=2)
    assert len(selected) == 2
    assert "signal_strong" in selected
    assert "signal_moderate" in selected


def test_regime_classification_model_predicts_discrete_regimes():
    rng = np.random.default_rng(42)
    # Two features: volatility proxy and trend proxy
    vol_feat = np.concatenate([rng.normal(0.1, 0.02, 60), rng.normal(0.4, 0.05, 60)])
    trend_feat = np.concatenate([rng.normal(0.0, 0.01, 60), rng.normal(0.05, 0.02, 60)])
    X = pd.DataFrame({"volatility": vol_feat, "trend": trend_feat})

    # Labels: 0 = LOW_VOL, 1 = HIGH_VOL
    y = pd.Series([0] * 60 + [1] * 60)

    model = RegimeClassificationModel(random_state=42)
    model.fit(X[:90], y[:90])
    preds = model.predict(X[90:])
    assert len(preds) == 30
    assert (preds == 1).sum() > 25  # High-accuracy regime detection


def test_detect_feature_drift_flags_distributional_shifts():
    rng = np.random.default_rng(42)
    ref = pd.DataFrame(
        {
            "stable_feature": rng.normal(0, 1, 100),
            "drifting_feature": rng.normal(0, 1, 100),
        }
    )
    curr = pd.DataFrame(
        {
            "stable_feature": rng.normal(0, 1, 100),
            # Shift mean by +3 standard deviations
            "drifting_feature": rng.normal(3, 1, 100),
        }
    )

    drift_report = detect_feature_drift(ref, curr, alpha=0.01)
    assert drift_report["drift_detected"] is True
    assert "drifting_feature" in drift_report["drifting_features"]
    assert "stable_feature" not in drift_report["drifting_features"]
