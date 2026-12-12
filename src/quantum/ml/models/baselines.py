"""Naive, statistical, and zero-return baseline models for benchmarking ML models."""

import numpy as np


class BaseEstimator:
    """Base interface for quantum ML estimators."""

    def fit(self, X: np.ndarray, y: np.ndarray) -> "BaseEstimator":
        raise NotImplementedError

    def predict(self, X: np.ndarray) -> np.ndarray:
        raise NotImplementedError


class HistoricalMeanRegressor(BaseEstimator):
    """Predicts the historical mean target of the training set."""

    def __init__(self):
        self.mean_value_ = 0.0

    def fit(self, X: np.ndarray, y: np.ndarray) -> "HistoricalMeanRegressor":
        y_arr = np.asarray(y, dtype=np.float64)
        if len(y_arr) == 0:
            raise ValueError("Training targets cannot be empty")
        self.mean_value_ = float(np.nanmean(y_arr))
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        n_samples = len(X)
        return np.full(n_samples, self.mean_value_, dtype=np.float64)


class ZeroReturnRegressor(BaseEstimator):
    """Predicts constant 0.0 return (no-alpha / efficient-market baseline)."""

    def fit(self, X: np.ndarray, y: np.ndarray) -> "ZeroReturnRegressor":
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        n_samples = len(X)
        return np.zeros(n_samples, dtype=np.float64)


class MajorityClassClassifier(BaseEstimator):
    """Predicts the most frequent class in the training set."""

    def __init__(self):
        self.majority_class_ = 0

    def fit(self, X: np.ndarray, y: np.ndarray) -> "MajorityClassClassifier":
        y_arr = np.asarray(y)
        if len(y_arr) == 0:
            raise ValueError("Training labels cannot be empty")
        vals, counts = np.unique(y_arr[~np.isnan(y_arr)], return_counts=True)
        if len(vals) == 0:
            raise ValueError("No valid labels found to fit majority class")
        self.majority_class_ = int(vals[np.argmax(counts)])
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        n_samples = len(X)
        return np.full(n_samples, self.majority_class_, dtype=int)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        n_samples = len(X)
        probs = np.zeros((n_samples, 2), dtype=np.float64)
        if self.majority_class_ == 1:
            probs[:, 1] = 1.0
        else:
            probs[:, 0] = 1.0
        return probs
