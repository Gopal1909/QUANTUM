"""Point-in-time and research pair discovery with cointegration and stability diagnostics."""

import itertools
from datetime import datetime
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from statsmodels.tsa.stattools import coint

from quantum.data.models import InstrumentId
from quantum.data.time import aware_timestamp

from .spread import estimate_half_life, estimate_hedge_ratio


class PairCandidate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    asset_a: InstrumentId
    asset_b: InstrumentId
    correlation: float = Field(ge=-1.0, le=1.0)
    coint_stat: float
    coint_pvalue: float = Field(ge=0.0, le=1.0)
    hedge_ratio: float
    intercept: float
    half_life: float = Field(gt=0.0)
    stability_score: float = Field(ge=0.0, le=1.0)
    selected_at: AwareDatetime | None = None
    selection_mode: Literal["POINT_IN_TIME", "FULL_SAMPLE_RESEARCH_UNSAFE_FOR_LIVE"]


def _evaluate_pair(
    s_a: pd.Series,
    s_b: pd.Series,
    name_a: str,
    name_b: str,
    min_correlation: float,
    max_coint_pvalue: float,
    max_half_life: float,
    min_stability: float,
    selected_at: datetime | None,
    selection_mode: Literal["POINT_IN_TIME", "FULL_SAMPLE_RESEARCH_UNSAFE_FOR_LIVE"],
) -> PairCandidate | None:
    # 1. Pearson correlation
    corr = float(np.corrcoef(s_a.to_numpy(), s_b.to_numpy())[0, 1])
    if corr < min_correlation or not np.isfinite(corr):
        return None

    # 2. Engle-Granger Cointegration
    try:
        coint_res = coint(s_a.to_numpy(), s_b.to_numpy(), trend="c", autolag="aic")
        stat = float(coint_res[0])
        pvalue = float(coint_res[1])
    except Exception:
        return None

    if pvalue > max_coint_pvalue or not np.isfinite(pvalue):
        return None

    # 3. Hedge ratio
    try:
        beta, alpha = estimate_hedge_ratio(s_a, s_b, method="ols")
    except ValueError:
        return None

    # 4. Spread & Half-life
    spread = s_a - beta * s_b - alpha
    try:
        hl = estimate_half_life(spread)
    except ValueError:
        return None

    if hl > max_half_life:
        return None

    # 5. Stability Score: check cointegration across rolling sub-segments
    # E.g., divide into 3 overlapping halves (0..66%, 17..83%, 33..100%)
    n = len(s_a)
    sub_windows = [
        (0, int(n * 0.65)),
        (int(n * 0.17), int(n * 0.82)),
        (int(n * 0.35), n),
    ]
    sub_passed = 0
    for start_idx, end_idx in sub_windows:
        sub_a = s_a.iloc[start_idx:end_idx].to_numpy()
        sub_b = s_b.iloc[start_idx:end_idx].to_numpy()
        try:
            sub_res = coint(sub_a, sub_b, trend="c", autolag="aic")
            if sub_res[1] <= max(0.10, max_coint_pvalue * 2):
                sub_passed += 1
        except Exception:
            pass

    stability = sub_passed / len(sub_windows)
    if stability < min_stability:
        return None

    return PairCandidate(
        asset_a=name_a,
        asset_b=name_b,
        correlation=corr,
        coint_stat=stat,
        coint_pvalue=pvalue,
        hedge_ratio=beta,
        intercept=alpha,
        half_life=hl,
        stability_score=stability,
        selected_at=selected_at,
        selection_mode=selection_mode,
    )


def discover_pairs(
    frame: pd.DataFrame,
    as_of: datetime | str,
    lookback: int = 120,
    min_correlation: float = 0.6,
    max_coint_pvalue: float = 0.05,
    max_half_life: float = 40.0,
    min_stability: float = 0.0,
) -> list[PairCandidate]:
    """Discover cointegrated pair candidates strictly point-in-time up to `as_of`."""
    if type(lookback) is not int or lookback < 30:
        raise ValueError("lookback must be an integer >= 30")

    cutoff = aware_timestamp(as_of, "as_of")
    causal_frame = frame.loc[(frame.timestamp <= cutoff) & (frame.available_at <= cutoff)].copy()

    if causal_frame.empty:
        return []

    return _search_universe(
        causal_frame,
        lookback=lookback,
        min_correlation=min_correlation,
        max_coint_pvalue=max_coint_pvalue,
        max_half_life=max_half_life,
        min_stability=min_stability,
        selected_at=cutoff,
        selection_mode="POINT_IN_TIME",
    )


def discover_pairs_full_sample(
    frame: pd.DataFrame,
    min_correlation: float = 0.6,
    max_coint_pvalue: float = 0.05,
    max_half_life: float = 40.0,
    min_stability: float = 0.0,
    lookback: int | None = None,
) -> list[PairCandidate]:
    """Full-sample research pair discovery; unsafe for live decision-making."""
    return _search_universe(
        frame,
        lookback=lookback,
        min_correlation=min_correlation,
        max_coint_pvalue=max_coint_pvalue,
        max_half_life=max_half_life,
        min_stability=min_stability,
        selected_at=None,
        selection_mode="FULL_SAMPLE_RESEARCH_UNSAFE_FOR_LIVE",
    )


def _search_universe(
    frame: pd.DataFrame,
    lookback: int | None,
    min_correlation: float,
    max_coint_pvalue: float,
    max_half_life: float,
    min_stability: float,
    selected_at: datetime | None,
    selection_mode: Literal["POINT_IN_TIME", "FULL_SAMPLE_RESEARCH_UNSAFE_FOR_LIVE"],
) -> list[PairCandidate]:
    instruments = sorted(frame.instrument.unique())
    if len(instruments) < 2:
        return []

    # Pivot closes onto synchronized timestamps
    pivoted = frame.pivot(index="timestamp", columns="instrument", values="close").dropna()
    if lookback is not None:
        pivoted = pivoted.iloc[-lookback:]

    if len(pivoted) < 30:
        return []

    candidates: list[PairCandidate] = []
    for inst_a, inst_b in itertools.combinations(instruments, 2):
        if inst_a not in pivoted.columns or inst_b not in pivoted.columns:
            continue
        s_a = pivoted[inst_a]
        s_b = pivoted[inst_b]
        cand = _evaluate_pair(
            s_a,
            s_b,
            inst_a,
            inst_b,
            min_correlation=min_correlation,
            max_coint_pvalue=max_coint_pvalue,
            max_half_life=max_half_life,
            min_stability=min_stability,
            selected_at=selected_at,
            selection_mode=selection_mode,
        )
        if cand is not None:
            candidates.append(cand)

    # Sort by cointegration pvalue ascending (strongest first)
    candidates.sort(key=lambda c: (c.coint_pvalue, -c.stability_score))
    return candidates


def rolling_pair_diagnostics(
    series_a: pd.Series, series_b: pd.Series, window: int = 60, step: int = 5
) -> pd.DataFrame:
    """Calculate causal rolling cointegration and correlation diagnostics."""
    if type(window) is not int or window < 30:
        raise ValueError("window must be an integer >= 30")
    if type(step) is not int or step < 1:
        raise ValueError("step must be an integer >= 1")

    # Align series
    joined = pd.concat([series_a, series_b], axis=1, join="inner").dropna()
    if len(joined) < window:
        raise ValueError("Insufficient observations for window")

    records = []
    for end_idx in range(window, len(joined) + 1, step):
        sub = joined.iloc[end_idx - window : end_idx]
        ts = sub.index[-1]
        a = sub.iloc[:, 0].to_numpy()
        b = sub.iloc[:, 1].to_numpy()

        corr = float(np.corrcoef(a, b)[0, 1])
        coint_res = coint(a, b, trend="c", autolag="aic")
        stat = float(coint_res[0])
        pvalue = float(coint_res[1])

        # Hedge ratio
        try:
            beta, alpha = estimate_hedge_ratio(sub.iloc[:, 0], sub.iloc[:, 1])
            spread = sub.iloc[:, 0] - beta * sub.iloc[:, 1] - alpha
            hl = estimate_half_life(spread)
        except ValueError:
            beta, alpha, hl = np.nan, np.nan, np.nan

        records.append(
            {
                "timestamp": ts,
                "correlation": corr,
                "coint_stat": stat,
                "coint_pvalue": pvalue,
                "hedge_ratio": beta,
                "half_life": hl,
            }
        )

    return pd.DataFrame(records)


def generate_cointegrated_universe(periods: int = 150, seed: int = 42) -> pd.DataFrame:
    """Generate 3 synthetic instruments where A and B are cointegrated, C is independent.

    Explicitly synthetic fixture for testing and research calibration only.
    """
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2024-01-01 15:30:00", periods=periods, freq="D", tz="Asia/Kolkata")

    # Common random walk
    w = 100.0 + np.cumsum(rng.normal(0, 1, periods))

    # Asset A: 1.0 * w + stationary AR(1) noise
    noise_a = np.zeros(periods)
    for t in range(1, periods):
        noise_a[t] = 0.6 * noise_a[t - 1] + rng.normal(0, 0.5)
    close_a = np.maximum(w + noise_a, 10.0)

    # Asset B: 2.0 * w + stationary AR(1) noise (cointegrated with A)
    noise_b = np.zeros(periods)
    for t in range(1, periods):
        noise_b[t] = 0.5 * noise_b[t - 1] + rng.normal(0, 0.5)
    close_b = np.maximum(2.0 * w + noise_b, 10.0)

    # Asset C: independent random walk
    close_c = np.maximum(100.0 + np.cumsum(rng.normal(0, 1.5, periods)), 10.0)

    rows = []
    for inst, prices in [
        ("NSE:SYNTH_A", close_a),
        ("NSE:SYNTH_B", close_b),
        ("NSE:SYNTH_C", close_c),
    ]:
        for dt, p in zip(dates, prices, strict=True):
            rows.append(
                {
                    "instrument": inst,
                    "timestamp": dt,
                    "available_at": dt,
                    "open": float(p),
                    "high": float(p * 1.01),
                    "low": float(p * 0.99),
                    "close": float(p),
                    "volume": 10000,
                }
            )
    return pd.DataFrame(rows).sort_values(["instrument", "timestamp"]).reset_index(drop=True)
