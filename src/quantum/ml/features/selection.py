"""Fold-safe feature selection and stability diagnostics."""

import numpy as np
import pandas as pd


def select_k_best_correlation(
    X: pd.DataFrame,
    y: pd.Series | np.ndarray,
    k: int = 5,
) -> list[str]:
    """Select top k features strictly based on absolute Pearson correlation with training targets.

    Must be executed inside training folds only, never using test/validation targets.
    """
    if not isinstance(X, pd.DataFrame):
        raise ValueError("X must be a pandas DataFrame")
    if k <= 0:
        raise ValueError("k must be a positive integer")

    y_arr = np.asarray(y, dtype=np.float64)
    if len(X) != len(y_arr):
        raise ValueError("X and y must have identical lengths")

    # Drop NaNs
    valid = ~np.isnan(y_arr)
    X_clean = X.iloc[valid]
    y_clean = y_arr[valid]

    corrs = {}
    for col in X_clean.columns:
        vals = X_clean[col].to_numpy(dtype=np.float64)
        valid_both = ~np.isnan(vals)
        if valid_both.sum() < 3:
            corrs[col] = 0.0
            continue
        v_sub = vals[valid_both]
        y_sub = y_clean[valid_both]
        std_v = np.std(v_sub)
        std_y = np.std(y_sub)
        if std_v == 0 or std_y == 0:
            corrs[col] = 0.0
        else:
            r = np.corrcoef(v_sub, y_sub)[0, 1]
            corrs[col] = abs(r) if np.isfinite(r) else 0.0

    sorted_features = sorted(corrs.keys(), key=lambda col: corrs[col], reverse=True)
    return sorted_features[: min(k, len(sorted_features))]
