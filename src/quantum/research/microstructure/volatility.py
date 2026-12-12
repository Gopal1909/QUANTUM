"""High-frequency realized volatility and microstructure noise diagnostics."""

import math
from typing import Any

import numpy as np


def calculate_realized_volatility(
    prices: np.ndarray | list[float],
    sampling_seconds: float = 1.0,
    annualized: bool = False,
    seconds_per_day: float = 22500.0,  # 6.25 hours for Indian equity cash session
) -> dict[str, Any]:
    """Calculate realized volatility from high-frequency mid-price series."""
    p = np.asarray(prices, dtype=float)
    if len(p) < 2:
        raise ValueError("At least 2 price observations required for volatility")
    if not np.isfinite(p).all() or (p <= 0).any():
        raise ValueError("Prices must be positive and finite")

    log_returns = np.diff(np.log(p))
    rv = float(np.sqrt(np.sum(log_returns**2)))

    ann_rv = (
        float(rv * math.sqrt(252.0 * seconds_per_day / sampling_seconds))
        if annualized and sampling_seconds > 0
        else None
    )

    return {
        "realized_volatility": rv,
        "n_returns": int(len(log_returns)),
        "sampling_seconds": float(sampling_seconds),
        "annualized_rv": ann_rv,
    }


def calculate_microstructure_noise(prices: np.ndarray | list[float]) -> dict[str, Any]:
    """Diagnostic for microstructure noise (bid-ask bounce) via return autocorrelation."""
    p = np.asarray(prices, dtype=float)
    if len(p) < 4:
        raise ValueError("At least 4 price observations required for noise analysis")

    log_returns = np.diff(np.log(p))
    r0 = log_returns[:-1] - log_returns[:-1].mean()
    r1 = log_returns[1:] - log_returns[1:].mean()

    denom = np.linalg.norm(r0) * np.linalg.norm(r1)
    ac1 = float(np.dot(r0, r1) / denom) if denom > 0 else 0.0

    return {
        "autocorrelation_lag_1": ac1,
        "interpretation": (
            "Negative autocorrelation indicates bid-ask bounce microstructure friction"
            if ac1 < -0.05
            else "No significant bid-ask bounce detected"
        ),
    }
