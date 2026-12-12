"""Approximate queue scenarios, never exchange-observed exact queue positions."""

import math
from dataclasses import dataclass


def _nonnegative(value: float, name: str) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError(f"{name} must be finite and nonnegative")


def queue_ahead(displayed: float, scenario: str) -> float:
    """Return hypothetical ahead volume; displayed depth cannot identify a queue."""
    _nonnegative(displayed, "displayed")
    if scenario not in {"optimistic", "baseline", "conservative"}:
        raise ValueError("unknown queue scenario")
    ahead = {"optimistic": 0.0, "baseline": 1.0, "conservative": 2.0}[scenario] * displayed
    _nonnegative(ahead, "estimated ahead")
    return ahead


@dataclass
class QueuePosition:
    """Mutable synthetic queue; sub-unit residual trade volume is discarded."""

    ahead: float
    remaining: int

    def __post_init__(self) -> None:
        _nonnegative(self.ahead, "ahead")
        if type(self.remaining) is not int or self.remaining < 0:
            raise ValueError("remaining must be a nonnegative integer")

    def cancel(self, volume: float, fraction: float) -> None:
        """Assume a fraction of cancelled volume was ahead; never fill orders."""
        self.__post_init__()
        _nonnegative(volume, "volume")
        _nonnegative(fraction, "fraction")
        if fraction > 1:
            raise ValueError("fraction must be in [0, 1]")
        self.ahead = max(0.0, self.ahead - volume * fraction)

    def trade(self, volume: float) -> int:
        """Consume ahead first, then fill whole units without exceeding volume."""
        self.__post_init__()
        _nonnegative(volume, "volume")
        consumed = min(volume, self.ahead)
        self.ahead -= consumed
        filled = min(self.remaining, math.floor(volume - consumed))
        self.remaining -= filled
        return filled
