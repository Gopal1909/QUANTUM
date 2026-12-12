import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from quantum.data import generate_synthetic


def test_features_are_per_symbol_causal_and_leave_warmup_unknown():
    from quantum.research.features import causal_features

    frame = generate_synthetic(periods=30).frame
    features = causal_features(frame, lookback=5)
    assert len(features) == len(frame)
    first = features.loc[features.instrument == "NSE:SYNTH_A"].reset_index(drop=True)
    prices = frame.loc[frame.instrument == "NSE:SYNTH_A", "close"].reset_index(drop=True)
    assert first.return_1.iloc[0] != first.return_1.iloc[0]
    assert first.momentum.iloc[:5].isna().all()
    assert first.momentum.iloc[5] == pytest.approx(prices.iloc[5] / prices.iloc[0] - 1)
    assert first.volatility.iloc[5] == pytest.approx(
        prices.pct_change(fill_method=None).iloc[1:6].std(ddof=1)
    )
    future = frame.copy()
    cutoff = frame.timestamp.unique()[15]
    mask = future.timestamp > cutoff
    future.loc[mask, ["open", "high", "low", "close"]] *= 3
    changed = causal_features(future, lookback=5)
    assert_frame_equal(
        features.loc[features.timestamp <= cutoff], changed.loc[changed.timestamp <= cutoff]
    )
    assert_frame_equal(frame, generate_synthetic(periods=30).frame)


@pytest.mark.parametrize("kind", ["missing", "late", "unsorted", "lookback"])
def test_features_fail_closed_on_incomplete_or_delayed_observations(kind):
    from quantum.research.features import causal_features

    frame = generate_synthetic(periods=20).frame.copy()
    lookback = 5
    if kind == "missing":
        frame.loc[0, "close"] = np.nan
    elif kind == "late":
        frame.loc[0, "available_at"] += pd.Timedelta(days=2)
    elif kind == "unsorted":
        frame = frame.iloc[::-1]
    else:
        lookback = True
    with pytest.raises(ValueError):
        causal_features(frame, lookback=lookback)


def test_chronological_folds_have_expanding_train_windows_and_purged_gap():
    from quantum.research.features import chronological_folds

    folds = chronological_folds(20, train_size=6, test_size=3, gap=2)
    assert len(folds) == 4
    for train, test in folds:
        assert train[0] == 0
        assert train[-1] + 3 == test[0]
        assert len(test) == 3
        assert np.intersect1d(train, test).size == 0
    assert folds[0][0].tolist() == list(range(6))
    assert folds[0][1].tolist() == [8, 9, 10]
    for args in [(5, 6, 3, 0), (20, 6, 3, -1), (20, True, 3, 1)]:
        with pytest.raises(ValueError):
            chronological_folds(args[0], args[1], args[2], gap=args[3])
