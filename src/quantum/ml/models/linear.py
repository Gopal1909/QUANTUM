"""Regularized linear models and logistic classification for financial ML."""

import numpy as np
from sklearn.linear_model import ElasticNet, Lasso, LogisticRegression, Ridge


class RidgeLinearRegressor:
    """L2-regularized linear regression."""

    def __init__(self, alpha: float = 1.0, random_state: int | None = 42):
        self.alpha = alpha
        self.random_state = random_state
        self._model = Ridge(alpha=alpha, random_state=random_state)

    def fit(self, X: np.ndarray, y: np.ndarray) -> "RidgeLinearRegressor":
        self._model.fit(X, y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self._model.predict(X)

    @property
    def coef_(self) -> np.ndarray:
        return self._model.coef_

    @property
    def intercept_(self) -> float:
        return float(self._model.intercept_)


class LassoLinearRegressor:
    """L1-regularized sparse linear regression."""

    def __init__(self, alpha: float = 1.0, random_state: int | None = 42):
        self.alpha = alpha
        self.random_state = random_state
        self._model = Lasso(alpha=alpha, random_state=random_state)

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LassoLinearRegressor":
        self._model.fit(X, y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self._model.predict(X)

    @property
    def coef_(self) -> np.ndarray:
        return self._model.coef_


class ElasticNetLinearRegressor:
    """Combined L1 and L2 regularized linear regression."""

    def __init__(self, alpha: float = 1.0, l1_ratio: float = 0.5, random_state: int | None = 42):
        self.alpha = alpha
        self.l1_ratio = l1_ratio
        self.random_state = random_state
        self._model = ElasticNet(alpha=alpha, l1_ratio=l1_ratio, random_state=random_state)

    def fit(self, X: np.ndarray, y: np.ndarray) -> "ElasticNetLinearRegressor":
        self._model.fit(X, y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self._model.predict(X)

    @property
    def coef_(self) -> np.ndarray:
        return self._model.coef_


class LogisticClassificationModel:
    """L2-regularized logistic regression for probability and direction forecasting."""

    def __init__(self, C: float = 1.0, random_state: int | None = 42):
        self.C = C
        self.random_state = random_state
        self._model = LogisticRegression(C=C, random_state=random_state, solver="lbfgs")

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LogisticClassificationModel":
        self._model.fit(X, y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self._model.predict(X)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        return self._model.predict_proba(X)

    @property
    def coef_(self) -> np.ndarray:
        return self._model.coef_
