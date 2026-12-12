"""Regime classification model using calibrated tree ensembles."""

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier


class RegimeClassificationModel:
    """Classifies market regimes (e.g., low-vol, high-vol, trending, mean-reverting)."""

    def __init__(
        self,
        n_estimators: int = 50,
        max_depth: int | None = 4,
        random_state: int | None = 42,
    ):
        self.classification = True
        self.random_state = random_state
        self._model = RandomForestClassifier(
            n_estimators=n_estimators,
            max_depth=max_depth,
            random_state=random_state,
        )

    def fit(
        self, X: np.ndarray | pd.DataFrame, y: np.ndarray | pd.Series
    ) -> "RegimeClassificationModel":
        X_arr = np.asarray(X, dtype=np.float64)
        y_arr = np.asarray(y)
        self._model.fit(X_arr, y_arr)
        return self

    def predict(self, X: np.ndarray | pd.DataFrame) -> np.ndarray:
        X_arr = np.asarray(X, dtype=np.float64)
        return self._model.predict(X_arr)

    def predict_proba(self, X: np.ndarray | pd.DataFrame) -> np.ndarray:
        X_arr = np.asarray(X, dtype=np.float64)
        return self._model.predict_proba(X_arr)

    @property
    def classes_(self) -> np.ndarray:
        return self._model.classes_
