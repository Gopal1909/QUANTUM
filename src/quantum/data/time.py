"""Timestamp inputs never infer a timezone for knowledge cutoffs."""

from datetime import datetime

import pandas as pd

from .models import MARKET_TIMEZONE


def aware_timestamp(value: str | datetime | pd.Timestamp, name: str) -> pd.Timestamp:
    if not isinstance(value, (str, datetime, pd.Timestamp)):
        raise ValueError(f"invalid {name}: requires timezone-aware timestamp")
    try:
        timestamp = pd.Timestamp(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid {name}") from exc
    if pd.isna(timestamp):
        raise ValueError(f"missing {name}; requires timezone-aware timestamp")
    if timestamp.tzinfo is None:
        raise ValueError(f"{name} must be timezone-aware")
    return timestamp.tz_convert(MARKET_TIMEZONE)
