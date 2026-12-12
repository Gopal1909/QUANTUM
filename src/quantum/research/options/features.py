"""Causal point-in-time options feature extraction and forward target labels.

Features are strictly causal, computed only from observations known as of t.
Labels look forward into the future and are explicitly tagged as targets
never to be used as decision-time features.
"""

import math
from datetime import datetime

import numpy as np
import pandas as pd

from quantum.research.options.models import OptionObservation


def extract_options_chain_features(
    observations: list[OptionObservation],
    as_of: datetime,
    spot: float,
    max_age_seconds: float = 3600.0,
) -> dict[str, object]:
    """Extract causal summary metrics across an options chain as of timestamp."""
    if not observations:
        raise ValueError("observations list cannot be empty")
    if spot <= 0:
        raise ValueError("spot price must be strictly positive")

    valid_obs = []
    for obs in observations:
        if not isinstance(obs, OptionObservation):
            raise ValueError("all items must be OptionObservation instances")
        obs.require_available(as_of, max_age_seconds=max_age_seconds)
        valid_obs.append(obs)

    put_vol, call_vol = 0, 0
    put_oi, call_oi = 0, 0
    atm_obs = None
    min_atm_diff = float("inf")
    otm_puts = []
    otm_calls = []

    for obs in valid_obs:
        strike = float(obs.contract.strike)
        is_call = obs.contract.option_type == "CALL"
        vol = obs.volume or 0
        oi = obs.open_interest or 0

        if is_call:
            call_vol += vol
            call_oi += oi
            if strike > spot:
                otm_calls.append(obs)
        else:
            put_vol += vol
            put_oi += oi
            if strike < spot:
                otm_puts.append(obs)

        diff = abs(strike - spot)
        if diff < min_atm_diff:
            min_atm_diff = diff
            atm_obs = obs

    atm_iv = (
        float(atm_obs.implied_volatility)
        if (atm_obs and atm_obs.implied_volatility is not None)
        else None
    )

    # Skew: OTM Put IV minus ATM IV
    otm_put_atm_skew = None
    if atm_iv is not None and otm_puts:
        # Pick the lowest strike OTM put with valid IV
        valid_otm_puts = [p for p in otm_puts if p.implied_volatility is not None]
        if valid_otm_puts:
            lowest_otm = min(valid_otm_puts, key=lambda p: float(p.contract.strike))
            otm_put_atm_skew = float(lowest_otm.implied_volatility) - atm_iv

    vol_ratio = (put_vol / call_vol) if call_vol > 0 else None
    oi_ratio = (put_oi / call_oi) if call_oi > 0 else None

    return {
        "as_of": as_of.isoformat(),
        "causal_as_of": as_of.isoformat(),
        "spot": spot,
        "quotes_count": len(valid_obs),
        "atm_iv": atm_iv,
        "put_call_volume_ratio": vol_ratio,
        "put_call_oi_ratio": oi_ratio,
        "total_put_volume": put_vol,
        "total_call_volume": call_vol,
        "total_put_oi": put_oi,
        "total_call_oi": call_oi,
        "otm_put_atm_skew": otm_put_atm_skew,
        "evidence_class": "CAUSAL_FEATURE_EXTRACTION",
    }


def make_options_volatility_labels(
    price_series: pd.Series,
    forward_horizon: int = 5,
    periods_per_year: float = 252.0,
) -> pd.DataFrame:
    """Compute strictly forward-looking realized volatility targets over horizon h."""
    if not isinstance(price_series, pd.Series):
        raise ValueError("price_series must be a pandas Series")
    if not isinstance(forward_horizon, int) or forward_horizon <= 0:
        raise ValueError("forward_horizon must be a positive integer")
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")
    if len(price_series) <= forward_horizon:
        raise ValueError("price_series length must exceed forward_horizon")

    log_returns = np.log(price_series / price_series.shift(1))

    # For each index t, compute sample std of log returns in [t+1, t+forward_horizon]
    # We can do this causally by rolling on inverted/shifted series, or forward rolling
    forward_vols = []
    n = len(price_series)
    returns_arr = log_returns.to_numpy()

    for i in range(n):
        if i + forward_horizon >= n:
            forward_vols.append(np.nan)
        else:
            # slice returns from i+1 to i+forward_horizon inclusive (length forward_horizon)
            window = returns_arr[i + 1 : i + 1 + forward_horizon]
            if len(window) > 1 and not np.isnan(window).any():
                vol = np.std(window, ddof=1) * math.sqrt(periods_per_year)
                forward_vols.append(float(vol))
            else:
                forward_vols.append(np.nan)

    df = pd.DataFrame(
        {
            "close": price_series.values,
            "forward_realized_vol": forward_vols,
        },
        index=price_series.index,
    )
    df.attrs["target_label"] = True
    df.attrs["warning"] = (
        "TARGET_LABEL: Forward-looking targets must never be used as inputs at decision time."
    )
    return df
