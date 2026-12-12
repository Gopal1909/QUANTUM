"""Theoretical research simulator for long-short pair spreads with borrow fees.

Explicitly research-only: short equity positions are not supported in live
cash execution or the default long-only simulation engine.
"""

import math
from typing import Any

import numpy as np
import pandas as pd

from .spread import calculate_spread, calculate_zscore


class ResearchPairsSimulator:
    """Theoretical long-short pairs simulator with borrow costs and turnover friction."""

    def __init__(
        self,
        initial_cash: float = 1_000_000.0,
        lookback: int = 30,
        entry_z: float = 2.0,
        exit_z: float = 0.5,
        borrow_fee_bps: float = 300.0,
        transaction_cost_bps: float = 10.0,
        periods_per_year: int = 252,
        allocation_fraction: float = 0.8,
    ):
        if isinstance(initial_cash, bool) or not math.isfinite(initial_cash) or initial_cash <= 0:
            raise ValueError("initial_cash must be positive and finite")
        if type(lookback) is not int or lookback < 5:
            raise ValueError("lookback must be an integer >= 5")
        if isinstance(entry_z, bool) or not math.isfinite(entry_z) or entry_z <= 0:
            raise ValueError("entry_z must be positive")
        if isinstance(exit_z, bool) or not math.isfinite(exit_z) or exit_z < 0 or exit_z >= entry_z:
            raise ValueError("exit_z must be >= 0 and < entry_z")
        if (
            isinstance(borrow_fee_bps, bool)
            or not math.isfinite(borrow_fee_bps)
            or borrow_fee_bps < 0
        ):
            raise ValueError("borrow_fee_bps must be non-negative")
        if (
            isinstance(transaction_cost_bps, bool)
            or not math.isfinite(transaction_cost_bps)
            or transaction_cost_bps < 0
        ):
            raise ValueError("transaction_cost_bps must be non-negative")

        self.initial_cash = initial_cash
        self.lookback = lookback
        self.entry_z = entry_z
        self.exit_z = exit_z
        self.borrow_fee_bps = borrow_fee_bps
        self.transaction_cost_bps = transaction_cost_bps
        self.periods_per_year = periods_per_year
        self.allocation_fraction = allocation_fraction

    def run(
        self,
        prices_a: pd.Series,
        prices_b: pd.Series,
        hedge_ratio: float = 1.0,
        intercept: float = 0.0,
    ) -> dict[str, Any]:
        """Run theoretical daily long-short simulation."""
        # Align series
        df = pd.concat([prices_a, prices_b], axis=1, join="inner").dropna()
        if len(df) <= self.lookback + 5:
            raise ValueError("Insufficient observations for research simulation")

        s_a = df.iloc[:, 0]
        s_b = df.iloc[:, 1]

        spread = calculate_spread(s_a, s_b, hedge_ratio=hedge_ratio, intercept=intercept)
        zscores = calculate_zscore(spread, lookback=self.lookback)

        daily_borrow_rate = (self.borrow_fee_bps / 10000.0) / self.periods_per_year
        tcost_rate = self.transaction_cost_bps / 10000.0

        qty_a = 0.0
        qty_b = 0.0
        position_state = (
            "FLAT"  # "LONG_SPREAD" (Long A, Short B) or "SHORT_SPREAD" (Short A, Long B)
        )

        total_gross_pnl = 0.0
        total_borrow_fees = 0.0
        total_tcosts = 0.0

        equity_curve = []
        valid_indices = range(self.lookback, len(df))

        for idx in valid_indices:
            dt = df.index[idx]
            p_a = float(s_a.iloc[idx])
            p_b = float(s_b.iloc[idx])
            z = float(zscores.iloc[idx])

            # 1. Price PnL from holding prior position from idx-1 to idx
            if idx > self.lookback:
                prev_p_a = float(s_a.iloc[idx - 1])
                prev_p_b = float(s_b.iloc[idx - 1])
                pnl_a = qty_a * (p_a - prev_p_a)
                pnl_b = qty_b * (p_b - prev_p_b)
                day_gross_pnl = pnl_a + pnl_b
                total_gross_pnl += day_gross_pnl

                # Borrow fee on short leg
                short_notional = 0.0
                if qty_a < 0:
                    short_notional += abs(qty_a * prev_p_a)
                if qty_b < 0:
                    short_notional += abs(qty_b * prev_p_b)

                day_borrow = short_notional * daily_borrow_rate
                total_borrow_fees += day_borrow

            # 2. Check signal for rebalance
            target_state = position_state
            if np.isfinite(z):
                if z <= -self.entry_z:
                    target_state = "LONG_SPREAD"  # Long A, Short B
                elif z >= self.entry_z:
                    target_state = "SHORT_SPREAD"  # Short A, Long B
                elif abs(z) <= self.exit_z:
                    target_state = "FLAT"

            # 3. Rebalance if state changed
            if target_state != position_state:
                current_nav = self.initial_cash + total_gross_pnl - total_borrow_fees - total_tcosts
                trade_capital = current_nav * self.allocation_fraction
                leg_capital = trade_capital * 0.5

                if target_state == "LONG_SPREAD":
                    target_qty_a = leg_capital / p_a
                    target_qty_b = -(leg_capital / p_b)
                elif target_state == "SHORT_SPREAD":
                    target_qty_a = -(leg_capital / p_a)
                    target_qty_b = leg_capital / p_b
                else:
                    target_qty_a = 0.0
                    target_qty_b = 0.0

                turnover_a = abs(target_qty_a - qty_a) * p_a
                turnover_b = abs(target_qty_b - qty_b) * p_b
                rebalance_cost = (turnover_a + turnover_b) * tcost_rate
                total_tcosts += rebalance_cost

                qty_a = target_qty_a
                qty_b = target_qty_b
                position_state = target_state

            current_nav = self.initial_cash + total_gross_pnl - total_borrow_fees - total_tcosts
            equity_curve.append(
                {
                    "timestamp": dt.isoformat(),
                    "equity": float(current_nav),
                    "zscore": z,
                    "state": position_state,
                }
            )

        net_pnl = total_gross_pnl - total_borrow_fees - total_tcosts
        nav_values = np.array([e["equity"] for e in equity_curve], dtype=float)
        peaks = np.maximum.accumulate(nav_values)
        drawdowns = 1.0 - nav_values / peaks
        max_dd = float(np.max(drawdowns)) if len(drawdowns) > 0 else 0.0

        daily_returns = (
            nav_values[1:] / nav_values[:-1] - 1.0 if len(nav_values) > 1 else np.array([])
        )
        std = float(daily_returns.std(ddof=1)) if len(daily_returns) > 1 else 0.0
        sharpe = (
            float(daily_returns.mean() / std * math.sqrt(self.periods_per_year))
            if std > 0
            else None
        )

        return {
            "result_class": "RESEARCH_ONLY_LONG_SHORT_SIMULATION",
            "initial_cash": float(self.initial_cash),
            "final_equity": float(nav_values[-1]) if len(nav_values) > 0 else self.initial_cash,
            "gross_pnl": float(total_gross_pnl),
            "borrow_fees": float(total_borrow_fees),
            "transaction_costs": float(total_tcosts),
            "net_pnl": float(net_pnl),
            "max_drawdown": max_dd,
            "sharpe": sharpe,
            "equity_curve": equity_curve,
            "limitation": (
                "Research-only theoretical simulation with synthetic shorting and borrow costs; "
                "NOT supported in live long-only cash execution."
            ),
        }
