"""Unit tests for ML prediction strategy adapter and artifact registry."""

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from quantum.ml.models.linear import RidgeLinearRegressor
from quantum.ml.registry.artifacts import ModelArtifact, ModelRegistry
from quantum.ml.strategy.prediction_strategy import MLPredictionStrategy
from quantum.ml.training.pipeline import MLPipeline


def test_model_registry_saves_and_loads_artifact_with_hash_verification(tmp_path: Path):
    registry = ModelRegistry(base_dir=tmp_path / "models")
    pipeline = MLPipeline(estimator=RidgeLinearRegressor(alpha=1.0), scale=True)
    X = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]])
    y = np.array([10.0, 20.0, 30.0])
    pipeline.fit(X, y)

    artifact = ModelArtifact(
        model_id="TEST:RIDGE_001",
        pipeline=pipeline,
        feature_names=["f1", "f2"],
        target_name="fwd_ret_5",
        metrics={"rmse": 0.05, "r2": 0.99},
        training_time=datetime(2026, 1, 1, tzinfo=UTC),
    )

    path = registry.save(artifact)
    assert path.exists()

    loaded = registry.load("TEST:RIDGE_001")
    assert loaded.model_id == "TEST:RIDGE_001"
    assert loaded.feature_names == ["f1", "f2"]
    assert loaded.target_name == "fwd_ret_5"
    assert np.allclose(
        loaded.pipeline.predict(np.array([[2.0, 3.0]])), pipeline.predict(np.array([[2.0, 3.0]]))
    )


def test_ml_prediction_strategy_generates_signals_and_respects_risk():
    pipeline = MLPipeline(estimator=RidgeLinearRegressor(alpha=1.0), scale=False)
    # Model predicts return = 2.0 * f1
    X = np.array([[-1.0], [0.0], [1.0]])
    y = np.array([-2.0, 0.0, 2.0])
    pipeline.fit(X, y)

    strategy = MLPredictionStrategy(
        strategy_id="ML_ALPHA_STRAT",
        pipeline=pipeline,
        feature_names=["ret_5"],
        symbol="TEST:STOCK",
        threshold=0.01,
    )

    # Negative prediction -> zero/flat or sell signal
    sig_neg = strategy.generate_signal_from_features(pd.Series({"ret_5": -0.05}))
    assert sig_neg["target_weight"] <= 0.0

    # Positive prediction above threshold -> positive weight
    sig_pos = strategy.generate_signal_from_features(pd.Series({"ret_5": 0.05}))
    assert sig_pos["target_weight"] > 0.0
    assert sig_pos["symbol"] == "TEST:STOCK"
