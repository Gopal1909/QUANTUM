"""Distributional drift detection and monitoring for ML features and predictions."""

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp


def detect_feature_drift(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    alpha: float = 0.05,
) -> dict:
    """Detect distribution shifts between baseline training and current observations using KS tests."""
    if not isinstance(reference, pd.DataFrame) or not isinstance(current, pd.DataFrame):
        raise ValueError("reference and current must be pandas DataFrames")
    if alpha <= 0 or alpha >= 1:
        raise ValueError("alpha must lie within (0, 1)")

    shared_cols = [c for c in reference.columns if c in current.columns]
    if not shared_cols:
        raise ValueError("No shared features between reference and current sets")

    results = {}
    drifting_features = []

    for col in shared_cols:
        ref_vals = reference[col].dropna().to_numpy(dtype=np.float64)
        curr_vals = current[col].dropna().to_numpy(dtype=np.float64)

        if len(ref_vals) < 5 or len(curr_vals) < 5:
            continue

        ks_stat, p_val = ks_2samp(ref_vals, curr_vals)
        is_drifting = bool(p_val < alpha)
        if is_drifting:
            drifting_features.append(col)

        results[col] = {
            "ks_statistic": float(ks_stat),
            "p_value": float(p_val),
            "is_drifting": is_drifting,
            "ref_mean": float(np.mean(ref_vals)),
            "curr_mean": float(np.mean(curr_vals)),
            "ref_std": float(np.std(ref_vals)),
            "curr_std": float(np.std(curr_vals)),
        }

    return {
        "drift_detected": len(drifting_features) > 0,
        "drifting_count": len(drifting_features),
        "total_features_tested": len(shared_cols),
        "drifting_features": drifting_features,
        "feature_details": results,
    }
