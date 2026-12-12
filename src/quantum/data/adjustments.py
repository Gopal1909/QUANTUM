"""Single-action, backward split/bonus adjustment of a raw research batch."""

from datetime import datetime
from fractions import Fraction
from math import isfinite
from numbers import Real

import numpy as np

from .models import DataBatch, Provenance, SplitAction, _require_action_microseconds
from .quality import validate_bars
from .time import aware_timestamp


def apply_split(
    batch: DataBatch,
    instrument: str,
    effective_at: datetime | str,
    ratio: float,
    known_at: datetime | str,
    as_of: datetime | str,
) -> DataBatch:
    """Copy raw bars into a single split/bonus-adjusted research price basis.

    The action must be known and effective as of the cutoff. This does not
    truncate future raw bars: use DatasetStore.read(as_of=...) for PIT slicing.
    Reapplying any action to an adjusted batch is refused. Action instants must
    be exactly representable at microsecond precision; bar/cutoff ns are retained.
    All output volumes are exact int64 values, including untouched bars.
    """
    effective = aware_timestamp(_require_action_microseconds(effective_at), "effective_at")
    known = aware_timestamp(_require_action_microseconds(known_at), "known_at")
    cutoff = aware_timestamp(as_of, "as_of")
    if isinstance(ratio, bool) or not isinstance(ratio, Real) or not isfinite(ratio) or ratio <= 0:
        raise ValueError("ratio must be positive and finite (new shares / old shares)")
    if batch.provenance.price_basis != "raw" or batch.provenance.actions:
        raise ValueError("already adjusted batch; start from raw data")
    if known > cutoff:
        raise ValueError("action unknown as_of")
    if effective > cutoff:
        raise ValueError("action not effective as_of")
    if not validate_bars(batch).valid:
        raise ValueError("invalid raw batch")
    if instrument not in set(batch.frame.instrument):
        raise ValueError("instrument absent from batch")
    frame = batch.frame.copy(deep=True)
    mask = (frame.instrument == instrument) & (frame.timestamp < effective)
    volumes = []
    fraction = Fraction(str(ratio))
    maximum_volume = np.iinfo(np.int64).max
    for volume, adjust in zip(frame.volume, mask, strict=True):
        integer = int(volume)
        if volume != integer or not 0 <= integer <= maximum_volume:
            raise ValueError("input volume must be an exact nonnegative int64 integer")
        adjusted = integer * fraction if adjust else Fraction(integer)
        if adjusted.denominator != 1 or adjusted > maximum_volume:
            raise ValueError(
                "adjusted volume must be an exact int64 integer; fractional volume is not rounded"
            )
        volumes.append(int(adjusted))
    for column in ("open", "high", "low", "close"):
        converted = frame[column].astype(float)
        if any(
            Fraction(str(original)) != Fraction(str(floating))
            for original, floating in zip(frame[column], converted, strict=True)
        ):
            raise ValueError("lossy price precision conversion to float64")
        frame[column] = converted
        frame.loc[mask, column] = frame.loc[mask, column] / ratio
    frame["volume"] = np.array(volumes, dtype=np.int64)
    action_available = max(known, effective)
    frame.loc[mask, "available_at"] = frame.loc[mask, "available_at"].map(
        lambda t: max(t, action_available)
    )
    action = SplitAction(
        instrument=instrument,
        effective_at=effective.to_pydatetime(),
        ratio=ratio,
        known_at=known.to_pydatetime(),
    )
    values = batch.provenance.model_dump()
    values.update(
        price_basis="split_adjusted",
        actions=(action,),
        notes=batch.provenance.notes
        + " Split-adjusted research prices; not historical tradable cash prices.",
    )
    result = DataBatch(frame, Provenance.model_validate(values))
    if not validate_bars(result).valid:
        raise ValueError("invalid adjusted batch: prices must remain positive and finite")
    return result
