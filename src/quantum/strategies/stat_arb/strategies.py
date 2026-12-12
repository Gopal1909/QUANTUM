"""Long-only pairs trading strategies compatible with the QUANTUM Strategy API."""

import math
from collections import defaultdict, deque

import numpy as np
import pandas as pd

from quantum.strategies.base import MarketBar, Signal, Strategy, StrategyContext

from .spread import estimate_hedge_ratio


class BasicPairsTradingStrategy(Strategy):
    """Long-only cash-equity relative-value pairs rotation strategy.

    When spread is cheap (z <= -entry_z): long Asset A, flat Asset B.
    When spread is rich (z >= +entry_z): long Asset B, flat Asset A.
    When spread reverts (|z| <= exit_z): exit to flat (both 0.0).
    Short selling is not simulated here to respect the long-only engine boundary.
    """

    def __init__(
        self,
        asset_a: str,
        asset_b: str,
        hedge_ratio: float = 1.0,
        intercept: float = 0.0,
        lookback: int = 30,
        entry_z: float = 2.0,
        exit_z: float = 0.5,
        target_weight: float = 0.1,
        name: str = "basic_pairs_trading",
    ):
        super().__init__(name)
        if type(lookback) is not int or lookback < 3:
            raise ValueError("lookback must be an integer >= 3")
        if isinstance(entry_z, bool) or not math.isfinite(entry_z) or entry_z <= 0:
            raise ValueError("entry_z must be a positive finite float")
        if isinstance(exit_z, bool) or not math.isfinite(exit_z) or exit_z < 0 or exit_z >= entry_z:
            raise ValueError("exit_z must be >= 0 and < entry_z")
        if (
            isinstance(target_weight, bool)
            or not math.isfinite(target_weight)
            or not 0 < target_weight <= 1
        ):
            raise ValueError("target_weight must be in (0, 1]")
        if isinstance(hedge_ratio, bool) or not math.isfinite(hedge_ratio):
            raise ValueError("hedge_ratio must be finite")

        self.asset_a = asset_a
        self.asset_b = asset_b
        self.hedge_ratio = hedge_ratio
        self.intercept = intercept
        self.lookback = lookback
        self.entry_z = entry_z
        self.exit_z = exit_z
        self.target_weight = target_weight

        self._history: dict[str, deque] = defaultdict(lambda: deque(maxlen=self.lookback * 2 + 1))
        self._position_state: str = "FLAT"  # "LONG_A", "LONG_B", "FLAT"

    def initialize(self, context: StrategyContext) -> None:
        super().initialize(context)
        self._history.clear()
        self._position_state = "FLAT"

    def on_market_data(self, bar: MarketBar) -> None:
        super().on_market_data(bar)
        if bar.instrument in {self.asset_a, self.asset_b}:
            self._history[bar.instrument].append(bar.close)

    def _compute_zscore(self, current_beta: float, current_alpha: float) -> float | None:
        hist_a = list(self._history[self.asset_a])
        hist_b = list(self._history[self.asset_b])
        min_len = min(len(hist_a), len(hist_b))
        if min_len <= self.lookback:
            return None

        closes_a = np.array(hist_a[-self.lookback :], dtype=float)
        closes_b = np.array(hist_b[-self.lookback :], dtype=float)
        spread = closes_a - current_beta * closes_b - current_alpha

        std = float(np.std(spread, ddof=1))
        if std <= 0 or not np.isfinite(std):
            return 0.0
        mean = float(np.mean(spread))
        current_spread = float(spread[-1])
        return (current_spread - mean) / std

    def generate_signals(self, context: StrategyContext) -> list[Signal]:
        if not self._active or self._blocked:
            return []

        bar_a = self._latest.get(self.asset_a)
        bar_b = self._latest.get(self.asset_b)
        if (
            bar_a is None
            or bar_b is None
            or bar_a.available_at != context.as_of
            or bar_b.available_at != context.as_of
        ):
            return []

        zscore = self._compute_zscore(self.hedge_ratio, self.intercept)
        if zscore is None:
            return []

        # Determine target state
        if zscore <= -self.entry_z:
            self._position_state = "LONG_A"
            w_a, w_b = self.target_weight, 0.0
            reason = f"spread cheap (z={zscore:.2f} <= -{self.entry_z})"
        elif zscore >= self.entry_z:
            self._position_state = "LONG_B"
            w_a, w_b = 0.0, self.target_weight
            reason = f"spread rich (z={zscore:.2f} >= {self.entry_z})"
        elif abs(zscore) <= self.exit_z:
            self._position_state = "FLAT"
            w_a, w_b = 0.0, 0.0
            reason = f"spread reverted (abs(z)={abs(zscore):.2f} <= {self.exit_z})"
        else:
            # Maintain existing state
            if self._position_state == "LONG_A":
                w_a, w_b = self.target_weight, 0.0
            elif self._position_state == "LONG_B":
                w_a, w_b = 0.0, self.target_weight
            else:
                w_a, w_b = 0.0, 0.0
            reason = f"holding state {self._position_state} (z={zscore:.2f})"

        return [
            Signal(
                instrument=self.asset_a, timestamp=context.as_of, target_weight=w_a, reason=reason
            ),
            Signal(
                instrument=self.asset_b, timestamp=context.as_of, target_weight=w_b, reason=reason
            ),
        ]


class RollingHedgeRatioPairsStrategy(BasicPairsTradingStrategy):
    """Pairs trading strategy with dynamically updated causal rolling OLS hedge ratio."""

    def __init__(
        self,
        asset_a: str,
        asset_b: str,
        lookback: int = 30,
        window: int = 60,
        entry_z: float = 2.0,
        exit_z: float = 0.5,
        target_weight: float = 0.1,
    ):
        super().__init__(
            asset_a=asset_a,
            asset_b=asset_b,
            hedge_ratio=1.0,
            lookback=lookback,
            entry_z=entry_z,
            exit_z=exit_z,
            target_weight=target_weight,
            name="rolling_pairs_trading",
        )
        if type(window) is not int or window < lookback:
            raise ValueError("window must be an integer >= lookback")
        self.window = window
        self._history = defaultdict(lambda: deque(maxlen=self.window * 2 + 1))
        self.current_hedge_ratio: float = 1.0

    def generate_signals(self, context: StrategyContext) -> list[Signal]:
        hist_a = list(self._history[self.asset_a])
        hist_b = list(self._history[self.asset_b])
        min_len = min(len(hist_a), len(hist_b))
        if min_len >= self.window:
            a = pd.Series(hist_a[-self.window :])
            b = pd.Series(hist_b[-self.window :])
            try:
                beta, alpha = estimate_hedge_ratio(a, b, method="ols")
                self.current_hedge_ratio = beta
                self.hedge_ratio = beta
                self.intercept = alpha
            except ValueError:
                pass
        return super().generate_signals(context)


class CointegrationPairsStrategy(BasicPairsTradingStrategy):
    """Pairs trading with periodic cointegration validity gating."""

    def __init__(
        self,
        asset_a: str,
        asset_b: str,
        lookback: int = 30,
        recompute_window: int = 60,
        max_coint_pvalue: float = 0.05,
        entry_z: float = 2.0,
        exit_z: float = 0.5,
        target_weight: float = 0.1,
    ):
        super().__init__(
            asset_a=asset_a,
            asset_b=asset_b,
            hedge_ratio=1.0,
            lookback=lookback,
            entry_z=entry_z,
            exit_z=exit_z,
            target_weight=target_weight,
            name="cointegration_pairs_trading",
        )
        self.recompute_window = recompute_window
        self.max_coint_pvalue = max_coint_pvalue
        self._history = defaultdict(
            lambda: deque(maxlen=max(self.lookback * 2 + 1, self.recompute_window * 2 + 1))
        )
        self._cointegrated = True

    def generate_signals(self, context: StrategyContext) -> list[Signal]:
        from statsmodels.tsa.stattools import coint

        hist_a = list(self._history[self.asset_a])
        hist_b = list(self._history[self.asset_b])
        min_len = min(len(hist_a), len(hist_b))
        if min_len >= self.recompute_window:
            a = np.array(hist_a[-self.recompute_window :], dtype=float)
            b = np.array(hist_b[-self.recompute_window :], dtype=float)
            try:
                pvalue = float(coint(a, b, trend="c", autolag="aic")[1])
                self._cointegrated = pvalue <= self.max_coint_pvalue
            except Exception:
                self._cointegrated = False

        if not self._cointegrated:
            self._position_state = "FLAT"
            return [
                Signal(
                    instrument=self.asset_a,
                    timestamp=context.as_of,
                    target_weight=0.0,
                    reason="cointegration_breakdown",
                ),
                Signal(
                    instrument=self.asset_b,
                    timestamp=context.as_of,
                    target_weight=0.0,
                    reason="cointegration_breakdown",
                ),
            ]
        return super().generate_signals(context)


class MultiPairPortfolioStrategy(Strategy):
    """Multi-pair relative-value strategy dividing target capital equally across active pairs."""

    def __init__(
        self,
        pairs: list[tuple[str, str]],
        lookback: int = 30,
        entry_z: float = 2.0,
        exit_z: float = 0.5,
        target_weight: float = 0.4,
        name: str = "multi_pair_portfolio",
    ):
        super().__init__(name)
        if not pairs:
            raise ValueError("pairs list cannot be empty")
        if (
            isinstance(target_weight, bool)
            or not math.isfinite(target_weight)
            or not 0 < target_weight <= 1
        ):
            raise ValueError("target_weight must be in (0, 1]")

        self.pairs = pairs
        self.lookback = lookback
        self.entry_z = entry_z
        self.exit_z = exit_z
        self.total_target_weight = target_weight
        self.pair_weight = target_weight / len(pairs)

        self._pair_strats: list[BasicPairsTradingStrategy] = [
            BasicPairsTradingStrategy(
                asset_a=a,
                asset_b=b,
                lookback=lookback,
                entry_z=entry_z,
                exit_z=exit_z,
                target_weight=self.pair_weight,
                name=f"{name}_pair_{i}",
            )
            for i, (a, b) in enumerate(pairs)
        ]

    def initialize(self, context: StrategyContext) -> None:
        super().initialize(context)
        for s in self._pair_strats:
            s.initialize(context)

    def on_market_data(self, bar: MarketBar) -> None:
        super().on_market_data(bar)
        for s in self._pair_strats:
            if bar.instrument in {s.asset_a, s.asset_b}:
                s.on_market_data(bar)

    def generate_signals(self, context: StrategyContext) -> list[Signal]:
        if not self._active or self._blocked:
            return []
        all_signals = []
        for s in self._pair_strats:
            all_signals.extend(s.generate_signals(context))
        return all_signals
