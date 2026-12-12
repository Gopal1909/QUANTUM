"""Quality reports never repair, reorder, or fill observations."""

import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_complex_dtype, is_numeric_dtype

from .models import BAR_COLUMNS, INSTRUMENT_PATTERN, MARKET_TIMEZONE, DataBatch, Provenance


@dataclass
class QualityReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {"valid": self.valid, **asdict(self)}


def validate_bars(
    batch: DataBatch,
    expected_timestamps: Iterable[datetime | str]
    | dict[str, Iterable[datetime | str]]
    | None = None,
) -> QualityReport:
    """Inspect canonical bars; optionally compare supplied per-instrument session instants.

    Missing observations cannot be inferred from an unverified exchange calendar.
    A shared iterable checks every observed instrument; a mapping can additionally
    detect instruments for which every expected bar is absent.
    """
    report = QualityReport()
    try:
        Provenance.model_validate(batch.provenance.model_dump(mode="python"))
    except (AttributeError, ValueError, TypeError) as exc:
        report.errors.append(f"invalid provenance: {exc}")
    frame = batch.frame
    if frame.columns.has_duplicates:
        report.errors.append("duplicate columns")
        return report
    missing = set(BAR_COLUMNS) - set(frame.columns)
    unknown = set(frame.columns) - set(BAR_COLUMNS)
    if missing:
        report.errors.append(f"missing columns: {sorted(missing)}")
    if unknown:
        report.errors.append(f"unknown columns: {sorted(unknown, key=str)}")
    if missing:
        return report
    if frame.empty:
        report.errors.append("empty bars")
    instruments_valid = frame.instrument.map(
        lambda s: isinstance(s, str) and re.fullmatch(INSTRUMENT_PATTERN, s) is not None
    ).all()
    if not instruments_valid:
        report.errors.append("invalid instrument; use exchange:symbol")
    temporal = True
    for column in ("timestamp", "available_at"):
        series = frame[column]
        if series.isna().any():
            report.errors.append(f"missing {column}")
            temporal = False
        if not isinstance(series.dtype, pd.DatetimeTZDtype):
            report.errors.append(f"{column} requires timezone-aware datetime dtype")
            temporal = False
        elif str(series.dt.tz) != MARKET_TIMEZONE:
            report.errors.append(f"{column} timezone must be {MARKET_TIMEZONE}")
            temporal = False
    if temporal:
        if (frame.available_at < frame.timestamp).any():
            report.errors.append("available_at precedes timestamp")
        if instruments_valid:
            if frame.duplicated(["instrument", "timestamp"]).any():
                report.errors.append("duplicate instrument/timestamp")
            ordered = pd.MultiIndex.from_frame(frame[["instrument", "timestamp"]])
            if not ordered.is_monotonic_increasing:
                report.errors.append("bars must be sorted by instrument then timestamp")
        if expected_timestamps is not None and instruments_valid:
            schedules = (
                expected_timestamps
                if isinstance(expected_timestamps, dict)
                else dict.fromkeys(frame.instrument.unique(), tuple(expected_timestamps))
            )
            for instrument, schedule in schedules.items():
                expected = []
                for instant in schedule:
                    timestamp = pd.Timestamp(instant)
                    if pd.isna(timestamp) or timestamp.tzinfo is None:
                        raise ValueError("expected timestamps must be timezone-aware")
                    expected.append(timestamp.tz_convert(MARKET_TIMEZONE))
                observed = set(frame.loc[frame.instrument == instrument, "timestamp"])
                missing = set(expected) - observed
                if missing:
                    report.errors.append(f"missing timestamps for {instrument}: {len(missing)}")
    if expected_timestamps is None:
        report.warnings.append(
            "missing session timestamps not checked: supply an explicit expected calendar"
        )
    numeric = True
    for column in ("open", "high", "low", "close", "volume"):
        series = frame[column]
        if (
            not is_numeric_dtype(series.dtype)
            or is_bool_dtype(series.dtype)
            or is_complex_dtype(series.dtype)
        ):
            report.errors.append(f"{column} must be numeric, not text or bool")
            numeric = False
            continue
        values = series.to_numpy(dtype=float, na_value=np.nan)
        if not np.isfinite(values).all():
            report.errors.append(f"{column} must be finite and nonmissing")
            numeric = False
        elif column == "volume":
            if ((values < 0) | (values != np.floor(values))).any():
                report.errors.append("volume must be a nonnegative integer")
        elif (values <= 0).any():
            report.errors.append(f"{column} must be positive")
    if numeric:
        # Row reductions promote mixed integer/float columns to float64.
        # Unbox NumPy scalars too: Python compares int/float without rounding
        # large integers first, including pandas nullable numeric columns.
        rows = (
            tuple(value.item() if isinstance(value, np.generic) else value for value in row)
            for row in frame[["open", "high", "low", "close"]].itertuples(index=False, name=None)
        )
        if any(
            high < max(opening, close, low) or low > min(opening, close, high)
            for opening, high, low, close in rows
        ):
            report.errors.append("invalid OHLC bounds")
        if temporal and not report.errors:
            changes = frame.groupby("instrument", sort=False).close.pct_change(fill_method=None)
            if (changes.abs() > 0.25).any():
                report.warnings.append(
                    "price outlier: absolute close-to-close return exceeds 25%; inspect, do not auto-repair"
                )
    return report
