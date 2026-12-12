"""Reproducible fixtures, never represented as actual exchange history."""

import re

import numpy as np
import pandas as pd

from .models import BAR_COLUMNS, INSTRUMENT_PATTERN, MARKET_TIMEZONE, DataBatch, Provenance

_INSTRUMENT = re.compile(INSTRUMENT_PATTERN)


def generate_synthetic(
    symbols: tuple[str, ...] = ("NSE:SYNTH_A", "NSE:SYNTH_B"),
    periods: int = 60,
    seed: int = 42,
    start: str = "2024-01-01",
    interval: str = "1d",
) -> DataBatch:
    """Generate seeded demonstration bars; periods counts bars per instrument.

    Start denotes a market calendar date, even when a time component is given.
    Naive start is a fixture date, not a timestamp imported from an external feed.
    Supported intervals: 1d, 1min, 5min, 15min; holidays are NOT verified.
    """
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if isinstance(periods, bool) or not isinstance(periods, int) or periods <= 0:
        raise ValueError("periods must be a positive integer")
    if not symbols or len(set(symbols)) != len(symbols):
        raise ValueError("symbols must be nonempty and unique")
    if any(not isinstance(s, str) or not _INSTRUMENT.fullmatch(s) for s in symbols):
        raise ValueError("symbols require exchange:symbol identifiers")
    allowed = {"1d": None, "1min": 1, "5min": 5, "15min": 15}
    if interval not in allowed:
        raise ValueError("interval must be 1d, 1min, 5min, or 15min")
    first = pd.Timestamp(start)
    if pd.isna(first):
        raise ValueError("start must be a nonmissing date")
    first = (
        first.tz_localize(MARKET_TIMEZONE)
        if first.tzinfo is None
        else first.tz_convert(MARKET_TIMEZONE)
    )
    minutes = allowed[interval]
    if minutes is None:
        timestamps = pd.bdate_range(first.normalize(), periods=periods) + pd.Timedelta(
            hours=15, minutes=30
        )
    else:
        bars_per_day = 375 // minutes
        days = pd.bdate_range(
            first.normalize(), periods=(periods + bars_per_day - 1) // bars_per_day
        )
        timestamps = pd.DatetimeIndex(
            [
                day + pd.Timedelta(hours=9, minutes=15 + offset)
                for day in days
                for offset in range(minutes, 376, minutes)
            ][:periods]
        )
    rng = np.random.default_rng(seed)
    rows = []
    for index, symbol in enumerate(symbols):
        previous = 100.0 + index * 50.0
        for timestamp in timestamps:
            opening = previous * np.exp(rng.normal(0, 0.003))
            closing = opening * np.exp(rng.normal(0, 0.01))
            high = max(opening, closing) * (1 + rng.uniform(0.001, 0.02))
            low = min(opening, closing) * (1 - rng.uniform(0.001, 0.02))
            rows.append(
                (
                    symbol,
                    timestamp,
                    timestamp,
                    opening,
                    high,
                    low,
                    closing,
                    int(rng.integers(1_000, 100_000)),
                )
            )
            previous = closing
    frame = pd.DataFrame(rows, columns=BAR_COLUMNS).sort_values(
        ["instrument", "timestamp"], ignore_index=True
    )
    provenance = Provenance(
        source="quantum.synthetic.v1",
        license="CC0-1.0",
        retrieved_at=timestamps[-1].to_pydatetime(),
        synthetic=True,
        calendar="DEMONSTRATION_WEEKDAYS_ONLY",
        notes="Synthetic fixture; weekday-only DEMONSTRATION calendar, NOT verified NSE holidays. No real market data. Retrieval time is the deterministic fixture horizon.",
    )
    return DataBatch(frame, provenance)
