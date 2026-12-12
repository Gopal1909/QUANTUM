"""Unit tests for chronological time-series splitting, purging, and embargoing."""

import pandas as pd

from quantum.ml.validation.splits import (
    PurgedKFold,
    TimeSeriesSplitter,
)


def make_times(n=100):
    return pd.date_range("2026-01-01", periods=n, freq="D", tz="UTC")


def test_time_series_splitter_expanding_and_rolling_preserve_chronology():
    times = make_times(100)
    # 3 folds, test_size=20, train_size=40
    splitter_exp = TimeSeriesSplitter(n_splits=3, test_size=20, train_size=40, expanding=True)
    folds_exp = list(splitter_exp.split(times))
    assert len(folds_exp) == 3

    for train_idx, test_idx in folds_exp:
        # Strict chronology: all train indices must be strictly before all test indices
        assert train_idx.max() < test_idx.min()
        # No overlap
        assert len(set(train_idx).intersection(set(test_idx))) == 0

    # In expanding mode, train fold sizes must grow
    assert len(folds_exp[0][0]) < len(folds_exp[1][0]) < len(folds_exp[2][0])

    # Rolling mode: train fold size is fixed
    splitter_roll = TimeSeriesSplitter(n_splits=3, test_size=20, train_size=40, expanding=False)
    folds_roll = list(splitter_roll.split(times))
    for train_idx, test_idx in folds_roll:
        assert len(train_idx) == 40
        assert len(test_idx) == 20


def test_purged_kfold_purges_overlapping_label_intervals_and_applies_embargo():
    """Purged cross validation purges train samples whose label span overlaps test period."""
    n = 100
    times = make_times(n)
    # Say label horizon is 5 days (so label at t ends at t + 5 days)
    label_end_times = times + pd.Timedelta(days=5)

    # 4 folds, embargo of 3 days
    pkf = PurgedKFold(n_splits=4, label_end_times=label_end_times, embargo_days=3)
    folds = list(pkf.split(times))

    assert len(folds) == 4
    for train_idx, test_idx in folds:
        test_start = times[test_idx.min()]
        test_end = times[test_idx.max()]
        embargo_end = test_end + pd.Timedelta(days=3)

        train_times = times[train_idx]
        train_label_ends = label_end_times[train_idx]

        # 1. No train sample whose label extends into test interval is allowed:
        # if train_time < test_start, then train_label_end must be < test_start!
        prior_train_mask = train_times < test_start
        assert (train_label_ends[prior_train_mask] < test_start).all()

        # 2. No train sample inside the test interval
        assert not ((train_times >= test_start) & (train_times <= test_end)).any()

        # 3. Post-test train samples must be after embargo_end:
        post_train_mask = train_times > test_end
        if post_train_mask.any():
            assert (train_times[post_train_mask] > embargo_end).all()
