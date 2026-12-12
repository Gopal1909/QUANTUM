"""Causal completed-bar features. Missing financial observations are not filled."""

from datetime import UTC, datetime

import numpy as np
import pandas as pd

from quantum.data import DataBatch, Provenance, validate_bars


def require_research_frame(frame: pd.DataFrame) -> None:
    """Validate values; reject delayed rows until a revision-aware scheduler exists."""
    provenance = Provenance(
        source="internal.validation",
        license="NOT_A_DATA_LICENCE",
        retrieved_at=datetime.now(UTC),
        synthetic=False,
    )
    report = validate_bars(DataBatch(frame, provenance))
    if not report.valid:
        raise ValueError(f"Invalid research bars: {report.errors}")
    if not frame.timestamp.equals(frame.available_at):
        raise ValueError(
            "Delayed/revised bars require a knowledge-time scheduler; not supported here"
        )


def causal_features(frame: pd.DataFrame, lookback: int = 20) -> pd.DataFrame:
    """Trailing features at bar end. They cannot justify same-bar execution.

    Volatility is unannualized sample standard deviation of trailing simple returns.
    Z-score uses the last lookback closes including the currently completed bar.
    Constant-window z-scores stay NaN instead of inventing a signal.
    """
    if type(lookback) is not int or lookback < 2:
        raise ValueError("lookback must be an integer >= 2")
    require_research_frame(frame)
    output = frame[["instrument", "timestamp", "available_at"]].copy()
    groups = frame.groupby("instrument", sort=False).close
    returns = groups.pct_change(fill_method=None)
    output["return_1"] = returns
    output["momentum"] = groups.pct_change(periods=lookback, fill_method=None)
    output["volatility"] = returns.groupby(frame.instrument, sort=False).transform(
        lambda sample: sample.rolling(lookback, min_periods=lookback).std(ddof=1)
    )
    mean = groups.transform(lambda sample: sample.rolling(lookback, min_periods=lookback).mean())
    std = groups.transform(
        lambda sample: sample.rolling(lookback, min_periods=lookback).std(ddof=1)
    )
    output["zscore"] = (frame.close - mean) / std.where(std > 0, np.nan)
    numeric = output[["return_1", "momentum", "volatility", "zscore"]].to_numpy()
    if np.isinf(numeric).any():
        raise ValueError("Nonfinite feature overflow")
    return output


def chronological_folds(
    n_samples: int, train_size: int, test_size: int, gap: int = 1, step: int | None = None
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding training, nonoverlapping full test windows, no shuffled observations.

    gap is a count of excluded observations, not elapsed days. Set it at least to
    the forward target horizon; these index splits do not fit or select models.
    """
    for name, value in (
        ("n_samples", n_samples),
        ("train_size", train_size),
        ("test_size", test_size),
    ):
        if type(value) is not int or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    if type(gap) is not int or gap < 0:
        raise ValueError("gap must be a nonnegative integer")
    step = test_size if step is None else step
    if type(step) is not int or step < test_size:
        raise ValueError("step must be an integer >= test_size (no overlapping test windows)")
    folds = []
    for end in range(train_size, n_samples - gap - test_size + 1, step):
        folds.append((np.arange(end), np.arange(end + gap, end + gap + test_size)))
    if not folds:
        raise ValueError("Insufficient observations for a complete train/gap/test fold")
    return folds
