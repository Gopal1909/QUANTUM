"""Point-in-time machine learning dataset container with strict causality invariants."""

import hashlib
from datetime import datetime
from typing import Self

import pandas as pd

from quantum.data.models import Provenance


class MLDataset:
    """Immutable point-in-time container for features, targets, and availability timestamps."""

    def __init__(
        self,
        features: pd.DataFrame,
        labels: pd.DataFrame | pd.Series,
        available_at: pd.Series | pd.DatetimeIndex,
        provenance: Provenance,
        dataset_id: str,
    ):
        if not isinstance(features, pd.DataFrame):
            raise ValueError("features must be a pandas DataFrame")
        if not isinstance(labels, (pd.DataFrame, pd.Series)):
            raise ValueError("labels must be a pandas DataFrame or Series")
        if not isinstance(provenance, Provenance):
            raise ValueError("provenance must be a Provenance instance")
        if not isinstance(dataset_id, str) or not dataset_id.strip():
            raise ValueError("dataset_id must be a non-empty string")

        if isinstance(labels, pd.Series):
            labels = labels.to_frame()

        if not features.index.equals(labels.index):
            raise ValueError("features and labels must have identical index")

        if not isinstance(features.index, pd.DatetimeIndex):
            raise ValueError("features index must be a DatetimeIndex")

        if features.index.tz is None:
            raise ValueError("features DatetimeIndex must be timezone-aware")

        if not features.index.is_monotonic_increasing or not features.index.is_unique:
            raise ValueError("features index must be strictly monotonically increasing and unique")

        if len(available_at) != len(features):
            raise ValueError("available_at must have identical length to features")

        if isinstance(available_at, pd.DatetimeIndex):
            available_series = pd.Series(available_at, index=features.index)
        elif isinstance(available_at, pd.Series):
            available_series = available_at.copy()
            available_series.index = features.index
        else:
            raise ValueError("available_at must be a DatetimeIndex or Series")

        if available_series.dt.tz is None:
            raise ValueError("available_at timestamps must be timezone-aware")

        # Strict causality check: available_at must be >= event timestamp
        event_times = features.index
        causality_violations = available_series < event_times
        if causality_violations.any():
            raise ValueError(
                "Causality violation: available_at must be >= event timestamp for all observations"
            )

        self._features = features.copy()
        self._labels = labels.copy()
        self._available_at = available_series
        self._provenance = provenance
        self._dataset_id = dataset_id

        # Deterministic SHA-256 content hash
        hasher = hashlib.sha256()
        hasher.update(dataset_id.encode("utf-8"))
        hasher.update(str(provenance.synthetic).encode("utf-8"))
        hasher.update(pd.util.hash_pandas_object(self._features, index=True).values.tobytes())
        hasher.update(pd.util.hash_pandas_object(self._labels, index=True).values.tobytes())
        hasher.update(pd.util.hash_pandas_object(self._available_at, index=True).values.tobytes())
        self._content_hash = hasher.hexdigest()

    @property
    def features(self) -> pd.DataFrame:
        return self._features

    @property
    def labels(self) -> pd.DataFrame:
        return self._labels

    @property
    def available_at(self) -> pd.Series:
        return self._available_at

    @property
    def provenance(self) -> Provenance:
        return self._provenance

    @property
    def dataset_id(self) -> str:
        return self._dataset_id

    @property
    def content_hash(self) -> str:
        return self._content_hash

    @property
    def synthetic(self) -> bool:
        return self._provenance.synthetic

    @property
    def n_samples(self) -> int:
        return len(self._features)

    @property
    def n_features(self) -> int:
        return self._features.shape[1]

    @property
    def feature_names(self) -> list[str]:
        return list(self._features.columns)

    @property
    def label_names(self) -> list[str]:
        return list(self._labels.columns)

    def as_of(self, cutoff: datetime) -> Self:
        """Return a sub-dataset containing only rows available strictly as of cutoff timestamp."""
        if not isinstance(cutoff, datetime):
            raise ValueError("cutoff must be a datetime instance")
        if cutoff.tzinfo is None:
            raise ValueError("cutoff must be timezone-aware")

        mask = self._available_at <= cutoff
        sub_feat = self._features.loc[mask]
        sub_lbl = self._labels.loc[mask]
        sub_avail = self._available_at.loc[mask]

        return self.__class__(
            features=sub_feat,
            labels=sub_lbl,
            available_at=sub_avail,
            provenance=self._provenance,
            dataset_id=f"{self._dataset_id}_as_of_{cutoff.isoformat()}",
        )
