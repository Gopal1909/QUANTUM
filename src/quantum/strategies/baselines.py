"""Unfitted long-only baselines. These do not establish predictive edge."""

import math
from collections import defaultdict, deque

from quantum.strategies.base import MarketBar, Signal, Strategy, StrategyContext


class TimeSeriesMomentum(Strategy):
    def __init__(self, lookback: int = 20, target_weight: float = 0.1):
        super().__init__("time_series_momentum")
        if type(lookback) is not int or lookback < 2:
            raise ValueError("lookback must be an integer >= 2")
        if (
            isinstance(target_weight, bool)
            or not math.isfinite(target_weight)
            or not 0 < target_weight <= 1
        ):
            raise ValueError("target_weight must be in (0, 1]")
        self.lookback = lookback
        self.target_weight = target_weight
        self._history = defaultdict(lambda: deque(maxlen=lookback + 1))

    def initialize(self, context: StrategyContext) -> None:
        super().initialize(context)
        self._history.clear()

    def on_market_data(self, bar: MarketBar) -> None:
        super().on_market_data(bar)
        self._history[bar.instrument].append(bar.close)

    def generate_signals(self, context: StrategyContext) -> list[Signal]:
        if not self._active or self._blocked:
            return []
        result = []
        for instrument, history in sorted(self._history.items()):
            bar = self._latest[instrument]
            if len(history) <= self.lookback or bar.available_at != context.as_of:
                continue
            weight = self.target_weight if history[-1] > history[0] else 0.0
            result.append(
                Signal(
                    instrument=instrument,
                    timestamp=context.as_of,
                    target_weight=weight,
                    reason="positive trailing return" if weight else "flat/down trailing return",
                )
            )
        return result


class ZScoreMeanReversion(TimeSeriesMomentum):
    """Buy a low trailing z-score; otherwise target cash. No shorting."""

    def __init__(self, lookback: int = 20, entry_z: float = 1.5, target_weight: float = 0.1):
        super().__init__(lookback=lookback, target_weight=target_weight)
        if isinstance(entry_z, bool) or not math.isfinite(entry_z) or entry_z <= 0:
            raise ValueError("entry_z must be finite and positive")
        self.name = "zscore_mean_reversion"
        self.entry_z = entry_z

    def generate_signals(self, context: StrategyContext) -> list[Signal]:
        if not self._active or self._blocked:
            return []
        result = []
        for instrument, history in sorted(self._history.items()):
            if (
                len(history) < self.lookback
                or self._latest[instrument].available_at != context.as_of
            ):
                continue
            values = list(history)[-self.lookback :]
            mean = math.fsum(values) / len(values)
            variance = math.fsum((value - mean) ** 2 for value in values) / (len(values) - 1)
            zscore = (values[-1] - mean) / math.sqrt(variance) if variance > 0 else 0.0
            weight = self.target_weight if zscore <= -self.entry_z else 0.0
            result.append(
                Signal(
                    instrument=instrument,
                    timestamp=context.as_of,
                    target_weight=weight,
                    reason=f"trailing zscore={zscore:.6g}",
                )
            )
        return result
