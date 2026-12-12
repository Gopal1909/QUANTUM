"""Multiple-testing safeguards and overfitting diagnostics for financial ML."""

import math
from collections.abc import Sequence

import numpy as np
from scipy.stats import norm


def benjamini_hochberg(
    p_values: Sequence[float],
    alpha: float = 0.05,
) -> tuple[np.ndarray, np.ndarray]:
    """Control the False Discovery Rate (FDR) using the Benjamini-Hochberg procedure.

    Returns:
        (rejected_mask, adjusted_p_values) in the original input order.
    """
    p_arr = np.asarray(p_values, dtype=np.float64)
    if len(p_arr) == 0:
        raise ValueError("p_values sequence cannot be empty")
    if (p_arr < 0).any() or (p_arr > 1).any():
        raise ValueError("p-values must lie within [0, 1]")
    if alpha <= 0 or alpha >= 1:
        raise ValueError("alpha must lie within (0, 1)")

    m = len(p_arr)
    sort_order = np.argsort(p_arr)
    sorted_p = p_arr[sort_order]

    # Threshold for each rank k (1-indexed): (k / m) * alpha
    ranks = np.arange(1, m + 1)
    thresholds = (ranks / m) * alpha

    # Find max k where sorted_p <= threshold
    significant_ranks = np.where(sorted_p <= thresholds)[0]
    rejected_sorted = np.zeros(m, dtype=bool)
    if len(significant_ranks) > 0:
        max_k = significant_ranks[-1]
        rejected_sorted[: max_k + 1] = True

    # Compute step-up adjusted p-values: q_{(i)} = min_{j >= i} min(1.0, (m / j) * p_{(j)})
    raw_adj = (m / ranks) * sorted_p
    adj_sorted = np.minimum.accumulate(raw_adj[::-1])[::-1]
    adj_sorted = np.clip(adj_sorted, 0.0, 1.0)

    # Restore original input ordering
    inv_sort = np.empty_like(sort_order)
    inv_sort[sort_order] = np.arange(m)

    return rejected_sorted[inv_sort], adj_sorted[inv_sort]


def deflated_sharpe_ratio(
    observed_sr: float,
    n_trials: int,
    var_trials: float,
    t_periods: int,
    skew: float = 0.0,
    kurtosis: float = 3.0,
) -> float:
    """Calculate the Deflated Sharpe Ratio (DSR) per Bailey and Lopez de Prado (2014).

    Accounts for selection bias from multiple testing, non-normality (skewness/kurtosis),
    and sample length.
    """
    if n_trials <= 0:
        raise ValueError("n_trials must be a positive integer")
    if var_trials < 0:
        raise ValueError("var_trials must be non-negative")
    if t_periods <= 1:
        raise ValueError("t_periods must be > 1")

    sr = float(observed_sr)
    std_trials = math.sqrt(var_trials)

    # Expected maximum Sharpe ratio under the null hypothesis of n_trials independent Gaussian tests
    if n_trials == 1 or std_trials == 0.0:
        expected_max_sr = 0.0
    else:
        # Extreme value expectation for Gaussian maxima with Euler-Mascheroni constant
        euler_mascheroni = 0.5772156649
        z1 = norm.ppf(1.0 - 1.0 / n_trials)
        z2 = norm.ppf(1.0 - 1.0 / (n_trials * math.e))
        expected_max_sr = std_trials * ((1.0 - euler_mascheroni) * z1 + euler_mascheroni * z2)

    # Variance of the Sharpe ratio estimator with skew and kurtosis adjustments
    sr_var = (1.0 - skew * sr + ((kurtosis - 1.0) / 4.0) * (sr**2)) / float(t_periods)
    if sr_var <= 0.0 or not math.isfinite(sr_var):
        return 0.5

    sr_std = math.sqrt(sr_var)
    z_stat = (sr - expected_max_sr) / sr_std
    dsr = float(norm.cdf(z_stat))
    return dsr
