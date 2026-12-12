"""Fold-safe ML pipeline for training, scaling, and evaluation without data leakage."""

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler


class MLPipeline:
    """Encapsulates feature preprocessing and model estimation strictly within training folds."""

    def __init__(self, estimator, scale: bool = False):
        self.estimator = estimator
        self.scale = scale
        self.scaler = StandardScaler() if scale else None
        self.is_fitted = False

    def fit(self, X: np.ndarray | pd.DataFrame, y: np.ndarray | pd.Series) -> "MLPipeline":
        X_arr = np.asarray(X, dtype=np.float64)
        y_arr = np.asarray(y)

        # Drop any rows where y is NaN
        valid_y = ~np.isnan(y_arr)
        X_arr = X_arr[valid_y]
        y_arr = y_arr[valid_y]

        if len(X_arr) == 0:
            raise ValueError("No valid training samples after dropping NaN labels")

        if self.scale and self.scaler is not None:
            # Fit scaler strictly on training samples only!
            X_arr = self.scaler.fit_transform(X_arr)

        self.estimator.fit(X_arr, y_arr)
        self.is_fitted = True
        return self

    def predict(self, X: np.ndarray | pd.DataFrame) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("Pipeline must be fitted before predict")
        X_arr = np.asarray(X, dtype=np.float64)
        if self.scale and self.scaler is not None:
            X_arr = self.scaler.transform(X_arr)
        return self.estimator.predict(X_arr)

    def predict_proba(self, X: np.ndarray | pd.DataFrame) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("Pipeline must be fitted before predict_proba")
        if not hasattr(self.estimator, "predict_proba"):
            raise AttributeError("Underlying estimator does not support predict_proba")
        X_arr = np.asarray(X, dtype=np.float64)
        if self.scale and self.scaler is not None:
            X_arr = self.scaler.transform(X_arr)
        return self.estimator.predict_proba(X_arr)

    def evaluate(
        self,
        X_test: np.ndarray | pd.DataFrame,
        y_test: np.ndarray | pd.Series,
    ) -> dict[str, float]:
        """Compute statistical regression or classification metrics on out-of-sample data."""
        X_arr = np.asarray(X_test, dtype=np.float64)
        y_arr = np.asarray(y_test)

        valid = ~np.isnan(y_arr)
        X_arr = X_arr[valid]
        y_arr = y_arr[valid]

        if len(y_arr) == 0:
            raise ValueError("Test labels contain no valid non-NaN observations")

        y_pred = self.predict(X_arr)

        # Check if classification
        is_classification = (
            hasattr(self.estimator, "classification") and self.estimator.classification
        )
        if not is_classification:
            # Check unique values
            unique_vals = np.unique(y_arr)
            if len(unique_vals) <= 2 and set(unique_vals).issubset({0, 1}):
                is_classification = True

        if is_classification:
            y_int = y_arr.astype(int)
            y_pred_int = np.round(y_pred).astype(int)

            metrics = {
                "accuracy": float(accuracy_score(y_int, y_pred_int)),
                "precision": float(precision_score(y_int, y_pred_int, zero_division=0)),
                "recall": float(recall_score(y_int, y_pred_int, zero_division=0)),
                "f1": float(f1_score(y_int, y_pred_int, zero_division=0)),
            }

            if hasattr(self.estimator, "predict_proba"):
                try:
                    probs = self.predict_proba(X_arr)[:, 1]
                    metrics["roc_auc"] = float(roc_auc_score(y_int, probs))
                    metrics["brier_score"] = float(brier_score_loss(y_int, probs))
                except Exception:
                    pass
            return metrics
        else:
            mae = float(mean_absolute_error(y_arr, y_pred))
            mse = float(mean_squared_error(y_arr, y_pred))
            rmse = float(np.sqrt(mse))
            r2 = float(r2_score(y_arr, y_pred))
            dir_acc = float(np.mean(np.sign(y_pred) == np.sign(y_arr)))

            return {
                "mae": mae,
                "mse": mse,
                "rmse": rmse,
                "r2": r2,
                "directional_accuracy": dir_acc,
            }
