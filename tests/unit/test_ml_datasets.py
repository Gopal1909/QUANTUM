"""Unit tests for MLDataset causal container and point-in-time constraints."""

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from quantum.data.models import Provenance
from quantum.ml.data.datasets import MLDataset

T0 = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def make_sample_frames(n_rows=20):
    times = pd.date_range("2026-01-01 09:15:00", periods=n_rows, freq="5min", tz="UTC")
    # Available 1 second after event time (causally valid)
    available = times + pd.Timedelta(seconds=1)
    features = pd.DataFrame(
        {
            "momentum_5": np.linspace(0.01, 0.05, n_rows),
            "volatility_20": np.linspace(0.15, 0.25, n_rows),
        },
        index=times,
    )
    labels = pd.DataFrame(
        {
            "fwd_ret_5": np.roll(features["momentum_5"].values, -1),
        },
        index=times,
    )
    # Mask final label to avoid lookahead at boundary
    labels.iloc[-1, :] = np.nan
    prov = Provenance(
        source="synthetic_ml_test",
        license="MIT",
        retrieved_at=T0,
        synthetic=True,
    )
    return times, available, features, labels, prov


def test_mldataset_initializes_with_aligned_features_and_labels():
    times, available, features, labels, prov = make_sample_frames(20)
    ds = MLDataset(
        features=features,
        labels=labels,
        available_at=available,
        provenance=prov,
        dataset_id="TEST:ML_DS_001",
    )

    assert ds.n_samples == 20
    assert ds.feature_names == ["momentum_5", "volatility_20"]
    assert ds.label_names == ["fwd_ret_5"]
    assert ds.dataset_id == "TEST:ML_DS_001"
    assert ds.synthetic is True
    assert len(ds.content_hash) == 64  # SHA-256


def test_mldataset_rejects_lookahead_where_available_precedes_event_time():
    times, available, features, labels, prov = make_sample_frames(10)
    # Introduce negative latency (future leakage: available before event occurred)
    bad_available = times - pd.Timedelta(seconds=1)

    with pytest.raises(
        ValueError, match="Causality violation: available_at must be >= event timestamp"
    ):
        MLDataset(
            features=features,
            labels=labels,
            available_at=bad_available,
            provenance=prov,
            dataset_id="TEST:LEAKAGE",
        )


def test_mldataset_causal_slice_filters_by_available_at_cutoff():
    times, available, features, labels, prov = make_sample_frames(20)
    ds = MLDataset(
        features=features,
        labels=labels,
        available_at=available,
        provenance=prov,
        dataset_id="TEST:SLICE",
    )

    cutoff = times[10] + pd.Timedelta(seconds=1)
    sliced = ds.as_of(cutoff)

    assert sliced.n_samples == 11
    assert (sliced.available_at <= cutoff).all()
    assert (sliced.features.index <= times[10]).all()
