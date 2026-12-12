"""Local option-chain adapters alongside, never disguised as, OHLCV providers."""

import json
from dataclasses import dataclass
from datetime import UTC
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pandas as pd

from quantum.data.models import Provenance
from quantum.data.providers import _local_path

from .models import OptionContract, OptionObservation


@dataclass(frozen=True)
class OptionDataset:
    observations: tuple[OptionObservation, ...]
    provenance: Provenance

    def __post_init__(self):
        prov = Provenance.model_validate(self.provenance.model_dump())
        observations = tuple(
            OptionObservation.model_validate(o.model_dump(warnings=False))
            for o in self.observations
        )
        keys = set()
        specs = {}
        previous = None
        for o in observations:
            if o.provenance != prov:
                raise ValueError("inconsistent dataset provenance")
            key = (o.contract.contract_id, o.exchange_timestamp)
            if key in keys:
                raise ValueError("duplicate contract observation")
            keys.add(key)
            if o.contract.contract_id in specs and specs[o.contract.contract_id] != o.contract:
                raise ValueError("conflicting contract specification")
            specs[o.contract.contract_id] = o.contract
            if previous is not None and o.receive_timestamp < previous:
                raise ValueError("observations must follow receive chronology; no silent sort")
            previous = o.receive_timestamp
        object.__setattr__(self, "observations", observations)
        object.__setattr__(self, "provenance", prov)

    @property
    def synthetic(self):
        return self.provenance.synthetic

    @property
    def dataset_version(self):
        # Normalize Decimal lexical representations: CSV and Parquet have same identity.
        def canonical(v):
            if isinstance(v, Decimal):
                # Formatting is exact and context-independent; normalize() rounds.
                text = format(v, "f")
                if "." in text:
                    text = text.rstrip("0").rstrip(".")
                return "0" if v.is_zero() else text
            if isinstance(v, dict):
                return {k: canonical(x) for k, x in v.items()}
            if isinstance(v, (tuple, list)):
                return [canonical(x) for x in v]
            if hasattr(v, "isoformat"):
                return v.isoformat()
            return v

        payload = canonical(
            {
                "provenance": self.provenance.model_dump(),
                "observations": [o.model_dump() for o in self.observations],
            }
        )
        return (
            "v1_"
            + sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
        )

    def as_of(self, instant):
        if not hasattr(instant, "tzinfo") or instant.tzinfo is None:
            raise ValueError("as_of must be timezone aware")
        instant = instant.astimezone(UTC)
        return OptionDataset(
            tuple(
                o
                for o in self.observations
                if o.exchange_timestamp <= instant and o.receive_timestamp <= instant
            ),
            self.provenance,
        )


def _load(frame, provenance):
    contracts = set(OptionContract.model_fields)
    records = []
    integer_fields = {"volume", "open_interest", "lot_size"}
    for row in frame.to_dict(orient="records"):
        row = {k: (None if pd.isna(v) else v) for k, v in row.items()}
        for key in integer_fields:
            v = row.get(key)
            if v is not None:
                # Permit CSV integer strings but reject fractional or boolean quantities.
                if isinstance(v, bool) or Decimal(str(v)) != Decimal(str(v)).to_integral_value():
                    raise ValueError(f"{key} must be integral")
                row[key] = int(Decimal(str(v)))
        spec = {k: row.pop(k) for k in contracts if k in row}
        record = OptionObservation(contract=OptionContract(**spec), provenance=provenance, **row)
        records.append(record)
    return OptionDataset(tuple(records), provenance)


@dataclass(frozen=True)
class OptionCSVProvider:
    path: str | Path
    provenance: Provenance

    def load(self) -> OptionDataset:
        return _load(pd.read_csv(_local_path(self.path), dtype=str), self.provenance)


@dataclass(frozen=True)
class OptionParquetProvider:
    path: str | Path
    provenance: Provenance

    def load(self) -> OptionDataset:
        return _load(pd.read_parquet(_local_path(self.path)), self.provenance)
