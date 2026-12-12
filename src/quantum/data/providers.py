"""Offline local-filesystem adapters; preserve rows without silent repair."""

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol, runtime_checkable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd

from .models import MARKET_TIMEZONE, DataBatch, Provenance


@runtime_checkable
class MarketDataProvider(Protocol):
    def load(self) -> DataBatch: ...


@dataclass(frozen=True)
class CSVProvider:
    path: str | Path
    provenance: Provenance
    source_timezone: str | None = None

    def load(self) -> DataBatch:
        return DataBatch(
            _normalize(pd.read_csv(_local_path(self.path)), self.source_timezone), self.provenance
        )


@dataclass(frozen=True)
class ParquetProvider:
    path: str | Path
    provenance: Provenance
    source_timezone: str | None = None

    def load(self) -> DataBatch:
        return DataBatch(
            _normalize(pd.read_parquet(_local_path(self.path)), self.source_timezone),
            self.provenance,
        )


def _local_path(value: str | Path) -> Path:
    """Reject URL dispatch and network/device paths before any reader or I/O."""
    if not isinstance(value, (str, Path)):
        raise ValueError("provider requires a local filesystem path")
    path = Path(value)
    # Check both spellings: pathlib can remove a leading ./ before URL dispatch.
    for candidate in (str(value), str(path)):
        text = candidate.lstrip()
        network = text.replace("\\", "/").startswith("//")
        scheme = re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", text)
        drive = re.match(r"^[A-Za-z]:[\\/](?![\\/])", text)
        if network or (scheme and not drive):
            raise ValueError(
                "provider requires a local filesystem path; URLs and network paths refused"
            )
    return path


def _normalize(frame: pd.DataFrame, source_timezone: str | None) -> pd.DataFrame:
    frame = frame.copy(deep=True)
    try:
        timezone = ZoneInfo(source_timezone) if source_timezone is not None else None
    except (ZoneInfoNotFoundError, TypeError) as exc:
        raise ValueError("invalid source_timezone") from exc
    for column in ("timestamp", "available_at"):
        if column not in frame.columns:
            continue
        values = []
        for value in frame[column]:
            if not isinstance(value, (str, datetime, pd.Timestamp)) and not pd.isna(value):
                raise ValueError(
                    f"invalid {column}: numeric epoch requires explicit unit conversion upstream"
                )
            try:
                timestamp = pd.Timestamp(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid {column}: {value!r}") from exc
            if pd.isna(timestamp):
                raise ValueError(f"missing {column}")
            if timestamp.tzinfo is None:
                if source_timezone is None:
                    raise ValueError(f"naive {column}; supply explicit source_timezone")
                try:
                    timestamp = timestamp.tz_localize(
                        timezone, ambiguous="raise", nonexistent="raise"
                    )
                except Exception as exc:
                    raise ValueError(
                        f"ambiguous or nonexistent {column} in source timezone"
                    ) from exc
            values.append(timestamp.tz_convert(MARKET_TIMEZONE))
        frame[column] = pd.Series(
            values, index=frame.index, dtype=f"datetime64[ns, {MARKET_TIMEZONE}]"
        )
    return frame
