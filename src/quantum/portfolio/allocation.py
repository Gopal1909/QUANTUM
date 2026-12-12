"""Small long-only allocation baselines; no automatic capital deployment."""

import math

import numpy as np
from scipy.optimize import minimize


def allocate(
    returns: np.ndarray,
    method: str = "equal_weight",
    max_weight: float = 1.0,
    gross_limit: float = 1.0,
) -> np.ndarray:
    """Rows are prior observations, columns are assets. Caller owns cutoff/licensing.

    Cash is retained when concentration caps prevent using the gross budget.
    Inverse volatility is not risk parity; no beta/sector neutrality is claimed.
    """
    values = np.asarray(returns)
    if (
        values.ndim != 2
        or values.shape[0] < 2
        or values.shape[1] < 1
        or values.dtype.kind not in "iuf"
        or not np.isfinite(values).all()
    ):
        raise ValueError("Need a finite real observation-by-asset matrix with >=2 rows")
    for name, value in (("max_weight", max_weight), ("gross_limit", gross_limit)):
        if isinstance(value, bool) or not math.isfinite(value) or not 0 < value <= 1:
            raise ValueError(f"{name} must be in (0,1]")
    if method not in {"equal_weight", "inverse_volatility", "minimum_variance"}:
        raise ValueError("Unknown allocation method")
    size = values.shape[1]
    budget = min(gross_limit, max_weight * size)
    if method == "equal_weight":
        return np.full(size, budget / size)
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            standard = values.std(axis=0, ddof=1)
    except FloatingPointError as exc:
        raise ValueError("Numerically unstable volatility computation") from exc
    if not np.isfinite(standard).all() or (standard <= 0).any():
        raise ValueError("Every asset must have finite nonzero historical volatility")
    if method == "minimum_variance":
        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                covariance = np.atleast_2d(np.cov(values, rowvar=False))
        except FloatingPointError as exc:
            raise ValueError("Numerically unstable covariance computation") from exc
        if not np.isfinite(covariance).all():
            raise ValueError("Invalid covariance")
        covariance = covariance / max(float(np.trace(covariance)), 1e-30)
        result = minimize(
            lambda weights: weights @ covariance @ weights,
            np.full(size, budget / size),
            method="SLSQP",
            bounds=[(0, max_weight)] * size,
            constraints=[{"type": "eq", "fun": lambda weights: weights.sum() - budget}],
            options={"ftol": 1e-12, "maxiter": 1000},
        )
        weights = result.x
        if (
            not result.success
            or not np.isfinite(weights).all()
            or (weights < -1e-8).any()
            or (weights > max_weight + 1e-8).any()
            or abs(weights.sum() - budget) > 1e-7
        ):
            raise ValueError(f"Constrained allocation failed: {result.message}")
        return weights
    raw = standard.min() / standard
    if not np.isfinite(raw).all() or (raw <= 0).any():
        raise ValueError("Numerically unstable inverse-volatility normalization")
    weights = np.zeros(size)
    remaining = np.ones(size, dtype=bool)
    balance = budget
    while remaining.any() and balance > 1e-12:
        indices = np.flatnonzero(remaining)
        denominator = raw[indices].sum()
        if not np.isfinite(denominator) or denominator <= 0:
            raise ValueError("Invalid inverse-volatility normalization")
        targets = raw[indices] / denominator * balance
        saturated = targets > max_weight
        if not saturated.any():
            weights[indices] = targets
            break
        chosen = indices[saturated]
        weights[chosen] = max_weight
        remaining[chosen] = False
        balance = budget - weights.sum()
    if (
        not np.isfinite(weights).all()
        or (weights < 0).any()
        or (weights > max_weight + 1e-8).any()
        or abs(weights.sum() - budget) > 1e-7
    ):
        raise ValueError("Nonfinite or invalid allocation weights")
    return weights
