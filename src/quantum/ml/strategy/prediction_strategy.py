"""ML prediction strategy adapter connecting model forecasts to the Strategy SDK and Risk layer."""

import numpy as np
import pandas as pd

from quantum.ml.training.pipeline import MLPipeline


class MLPredictionStrategy:
    """Generates standardized portfolio allocation signals from ML model predictions.

    Maintains long-only execution boundary: negative return forecasts produce 0.0 target weight.
    All orders generated from signals must pass through the mandatory RiskGate.
    """

    def __init__(
        self,
        strategy_id: str,
        pipeline: MLPipeline,
        feature_names: list[str],
        symbol: str,
        threshold: float = 0.0,
        max_target_weight: float = 0.25,
    ):
        self.strategy_id = strategy_id
        self.pipeline = pipeline
        self.feature_names = feature_names
        self.symbol = symbol
        self.threshold = threshold
        self.max_target_weight = max_target_weight

    def generate_signal_from_features(self, features: pd.Series | dict) -> dict:
        """Generate allocation signal strictly from point-in-time features."""
        feat_series = pd.Series(features) if isinstance(features, dict) else features

        # Extract features in the exact ordering required by the fitted pipeline
        missing = [f for f in self.feature_names if f not in feat_series]
        if missing:
            raise ValueError(f"Features missing required inputs: {missing}")

        x_vec = feat_series[self.feature_names].to_numpy(dtype=np.float64).reshape(1, -1)
        pred = float(self.pipeline.predict(x_vec)[0])

        # Long-only boundary: non-positive forecast or below threshold yields 0 weight
        if pred < self.threshold or pred <= 0.0:
            target_weight = 0.0
        else:
            # Scale linearly up to max_target_weight
            scale = (
                min(1.0, pred / (self.threshold + 0.02))
                if self.threshold > 0
                else min(1.0, pred / 0.02)
            )
            target_weight = float(scale * self.max_target_weight)

        return {
            "strategy_id": self.strategy_id,
            "symbol": self.symbol,
            "predicted_return": pred,
            "target_weight": target_weight,
            "threshold": self.threshold,
            "model_evidence": "ML_PREDICTION_SIGNAL",
            "execution_mode": "LONG_ONLY_FUNDED",
        }
