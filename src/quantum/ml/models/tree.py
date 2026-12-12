"""Tree-based models (Random Forest, Gradient Boosting, HistGradientBoosting) for financial ML."""

import numpy as np
from sklearn.ensemble import (
    GradientBoostingClassifier,
    GradientBoostingRegressor,
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)


class RandomForestModel:
    """Random Forest regressor or classifier with reproducible seed."""

    def __init__(
        self,
        n_estimators: int = 100,
        max_depth: int | None = None,
        min_samples_leaf: int = 5,
        classification: bool = False,
        random_state: int | None = 42,
    ):
        self.classification = classification
        if classification:
            self._model = RandomForestClassifier(
                n_estimators=n_estimators,
                max_depth=max_depth,
                min_samples_leaf=min_samples_leaf,
                random_state=random_state,
            )
        else:
            self._model = RandomForestRegressor(
                n_estimators=n_estimators,
                max_depth=max_depth,
                min_samples_leaf=min_samples_leaf,
                random_state=random_state,
            )

    def fit(self, X: np.ndarray, y: np.ndarray) -> "RandomForestModel":
        self._model.fit(X, y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self._model.predict(X)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        if not self.classification:
            raise AttributeError("predict_proba is only available for classification models")
        return self._model.predict_proba(X)

    @property
    def feature_importances_(self) -> np.ndarray:
        return self._model.feature_importances_


class GradientBoostingModel:
    """Gradient Boosting regressor or classifier."""

    def __init__(
        self,
        n_estimators: int = 100,
        learning_rate: float = 0.05,
        max_depth: int = 3,
        classification: bool = False,
        random_state: int | None = 42,
    ):
        self.classification = classification
        if classification:
            self._model = GradientBoostingClassifier(
                n_estimators=n_estimators,
                learning_rate=learning_rate,
                max_depth=max_depth,
                random_state=random_state,
            )
        else:
            self._model = GradientBoostingRegressor(
                n_estimators=n_estimators,
                learning_rate=learning_rate,
                max_depth=max_depth,
                random_state=random_state,
            )

    def fit(self, X: np.ndarray, y: np.ndarray) -> "GradientBoostingModel":
        self._model.fit(X, y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self._model.predict(X)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        if not self.classification:
            raise AttributeError("predict_proba is only available for classification models")
        return self._model.predict_proba(X)

    @property
    def feature_importances_(self) -> np.ndarray:
        return self._model.feature_importances_


class HistGradientBoostingModel:
    """Fast histogram-based Gradient Boosting for larger datasets."""

    def __init__(
        self,
        max_iter: int = 100,
        learning_rate: float = 0.05,
        classification: bool = False,
        random_state: int | None = 42,
    ):
        self.classification = classification
        if classification:
            self._model = HistGradientBoostingClassifier(
                max_iter=max_iter,
                learning_rate=learning_rate,
                random_state=random_state,
            )
        else:
            self._model = HistGradientBoostingRegressor(
                max_iter=max_iter,
                learning_rate=learning_rate,
                random_state=random_state,
            )

    def fit(self, X: np.ndarray, y: np.ndarray) -> "HistGradientBoostingModel":
        self._model.fit(X, y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self._model.predict(X)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        if not self.classification:
            raise AttributeError("predict_proba is only available for classification models")
        return self._model.predict_proba(X)
