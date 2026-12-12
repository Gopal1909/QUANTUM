"""Chronological, purged, and embargoed time-series splitters for financial ML."""

from collections.abc import Iterator
from datetime import timedelta

import numpy as np
import pandas as pd


class TimeSeriesSplitter:
    """Chronological expanding or rolling window time-series splitter."""

    def __init__(
        self,
        n_splits: int,
        test_size: int,
        train_size: int | None = None,
        gap: int = 0,
        expanding: bool = True,
    ):
        if n_splits <= 0:
            raise ValueError("n_splits must be a positive integer")
        if test_size <= 0:
            raise ValueError("test_size must be a positive integer")
        if gap < 0:
            raise ValueError("gap must be non-negative")
        if not expanding and (train_size is None or train_size <= 0):
            raise ValueError("train_size must be a positive integer when expanding=False")

        self.n_splits = n_splits
        self.test_size = test_size
        self.train_size = train_size
        self.gap = gap
        self.expanding = expanding

    def split(
        self, X: pd.DatetimeIndex | pd.DataFrame | pd.Series
    ) -> Iterator[tuple[np.ndarray, np.ndarray]]:
        n = len(X)
        total_test = self.n_splits * self.test_size
        min_train = self.train_size if self.train_size is not None else self.test_size

        if n < min_train + self.gap + total_test:
            raise ValueError(
                f"Data length {n} is insufficient for {self.n_splits} splits with "
                f"test_size={self.test_size}, gap={self.gap}, train_size={min_train}"
            )

        indices = np.arange(n)
        first_test_start = n - total_test

        for i in range(self.n_splits):
            test_start = first_test_start + i * self.test_size
            test_end = test_start + self.test_size
            train_end = test_start - self.gap

            if self.expanding:
                train_start = 0
            else:
                train_start = train_end - self.train_size
                if train_start < 0:
                    raise ValueError("train_start fell below zero in rolling mode")

            train_idx = indices[train_start:train_end]
            test_idx = indices[test_start:test_end]
            yield train_idx, test_idx


class PurgedKFold:
    """K-Fold cross-validation with label overlap purging and post-test embargoing.

    Prevents target leakage when forward-looking labels overlap between
    train and validation periods, as formulated by Marcos Lopez de Prado.
    """

    def __init__(
        self,
        n_splits: int,
        label_end_times: pd.Series | pd.DatetimeIndex,
        embargo_days: float = 0.0,
    ):
        if n_splits <= 1:
            raise ValueError("n_splits must be > 1")
        if embargo_days < 0:
            raise ValueError("embargo_days must be non-negative")

        if isinstance(label_end_times, pd.DatetimeIndex):
            self.label_end_times = pd.Series(label_end_times)
        elif isinstance(label_end_times, pd.Series):
            self.label_end_times = label_end_times.copy()
        else:
            raise ValueError("label_end_times must be a DatetimeIndex or Series")

        self.n_splits = n_splits
        self.embargo = timedelta(days=embargo_days)

    def split(
        self, X: pd.DatetimeIndex | pd.DataFrame | pd.Series
    ) -> Iterator[tuple[np.ndarray, np.ndarray]]:
        times = X if isinstance(X, pd.DatetimeIndex) else X.index
        if not isinstance(times, pd.DatetimeIndex) or times.tz is None:
            raise ValueError("Input must have a timezone-aware DatetimeIndex")

        n = len(times)
        if len(self.label_end_times) != n:
            raise ValueError("label_end_times length must match input length")

        indices = np.arange(n)
        test_bounds = np.linspace(0, n, self.n_splits + 1, dtype=int)

        label_ends = pd.DatetimeIndex(self.label_end_times)

        for i in range(self.n_splits):
            test_start_idx = test_bounds[i]
            test_end_idx = test_bounds[i + 1]

            test_idx = indices[test_start_idx:test_end_idx]
            test_start_time = times[test_start_idx]
            test_end_time = times[test_end_idx - 1]
            embargo_end_time = test_end_time + self.embargo

            # Training candidate mask: exclude test block
            train_mask = np.ones(n, dtype=bool)
            train_mask[test_start_idx:test_end_idx] = False

            # 1. Purge: if sample is before test block, its label end time must be < test_start_time
            # Any sample whose label end time >= test_start_time leaks into test and must be purged
            if test_start_idx > 0:
                prior_leakage = label_ends[:test_start_idx] >= test_start_time
                train_mask[:test_start_idx] &= ~prior_leakage

            # 2. Embargo: if sample is after test block, its timestamp must be > embargo_end_time
            if test_end_idx < n:
                post_embargo = times[test_end_idx:] <= embargo_end_time
                train_mask[test_end_idx:] &= ~post_embargo

            train_idx = indices[train_mask]
            yield train_idx, test_idx
