"""Unit tests for ML models, baselines, and fold-safe pipeline execution."""

import numpy as np
import pandas as pd

from quantum.ml.models.baselines import (
    HistoricalMeanRegressor,
    MajorityClassClassifier,
    ZeroReturnRegressor,
)
from quantum.ml.models.linear import (
    LogisticClassificationModel,
    RidgeLinearRegressor,
)
from quantum.ml.models.tree import (
    RandomForestModel,
)
from quantum.ml.training.pipeline import MLPipeline


def make_synthetic_dataset(n_samples=100, n_features=4, seed=42):
    rng = np.random.default_rng(seed)
    X = rng.normal(0, 1, size=(n_samples, n_features))
    # True signal: linear combination + noise
    weights = np.array([1.5, -2.0, 0.5, 0.0])
    y_reg = X @ weights + rng.normal(0, 0.5, size=n_samples)
    y_cls = (y_reg > 0).astype(int)

    return X, y_reg, y_cls


def test_naive_baselines_train_and_predict_expected_values():
    X, y_reg, y_cls = make_synthetic_dataset(50)

    # Historical Mean
    mean_model = HistoricalMeanRegressor()
    mean_model.fit(X[:40], y_reg[:40])
    preds = mean_model.predict(X[40:])
    assert len(preds) == 10
    assert np.allclose(preds, np.mean(y_reg[:40]))

    # Zero Return
    zero_model = ZeroReturnRegressor()
    zero_model.fit(X[:40], y_reg[:40])
    assert np.allclose(zero_model.predict(X[40:]), 0.0)

    # Majority Class
    majority_model = MajorityClassClassifier()
    majority_model.fit(X[:40], y_cls[:40])
    maj_class = int(pd.Series(y_cls[:40]).mode().iloc[0])
    assert np.allclose(majority_model.predict(X[40:]), maj_class)


def test_linear_and_tree_models_beat_naive_baselines_on_planted_signal():
    X, y_reg, y_cls = make_synthetic_dataset(200, seed=42)
    X_train, X_test = X[:150], X[150:]
    y_train, y_test = y_reg[:150], y_reg[150:]

    # Pipeline with scaling fitted strictly on train
    pipe_ridge = MLPipeline(estimator=RidgeLinearRegressor(alpha=1.0), scale=True)
    pipe_ridge.fit(X_train, y_train)
    metrics_ridge = pipe_ridge.evaluate(X_test, y_test)

    # Baseline: Zero model
    pipe_zero = MLPipeline(estimator=ZeroReturnRegressor(), scale=False)
    pipe_zero.fit(X_train, y_train)
    metrics_zero = pipe_zero.evaluate(X_test, y_test)

    # Ridge with true planted signal must have lower MSE than zero baseline
    assert metrics_ridge["rmse"] < metrics_zero["rmse"]
    assert metrics_ridge["r2"] > 0.5  # Significant signal recovery

    # Random forest regressor
    pipe_rf = MLPipeline(estimator=RandomForestModel(n_estimators=30, random_state=42), scale=False)
    pipe_rf.fit(X_train, y_train)
    metrics_rf = pipe_rf.evaluate(X_test, y_test)
    assert metrics_rf["rmse"] < metrics_zero["rmse"]


def test_classification_pipeline_computes_accuracy_and_auc():
    X, y_reg, y_cls = make_synthetic_dataset(150, seed=42)
    X_train, X_test = X[:100], X[100:]
    y_train, y_test = y_cls[:100], y_cls[100:]

    pipe_logit = MLPipeline(estimator=LogisticClassificationModel(random_state=42), scale=True)
    pipe_logit.fit(X_train, y_train)
    metrics = pipe_logit.evaluate(X_test, y_test)

    assert "accuracy" in metrics
    assert "roc_auc" in metrics
    assert metrics["roc_auc"] > 0.7  # Recovers signal
