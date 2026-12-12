"""Walk-forward pair selection, parameter sensitivity, and capacity diagnostics."""

from typing import Any

import pandas as pd

from quantum.analytics.performance import performance_report
from quantum.backtesting.engine import BacktestEngine, SimulationConfig
from quantum.data import DataBatch, validate_bars
from quantum.execution.costs import CostSchedule
from quantum.research.features import chronological_folds, require_research_frame
from quantum.risk.engine import RiskLimits

from .discovery import discover_pairs
from .research_simulator import ResearchPairsSimulator
from .strategies import BasicPairsTradingStrategy


def walk_forward_stat_arb(
    batch: DataBatch,
    train_size: int = 60,
    test_size: int = 20,
    gap: int = 1,
    min_correlation: float = 0.6,
    max_coint_pvalue: float = 0.05,
    max_half_life: float = 30.0,
) -> dict[str, Any]:
    """Walk-forward stat arb evaluation with causal point-in-time pair selection."""
    quality = validate_bars(batch)
    if not quality.valid:
        raise ValueError(f"Invalid batch data: {quality.errors}")
    require_research_frame(batch.frame)

    instants = sorted(batch.frame.timestamp.unique())
    splits = chronological_folds(len(instants), train_size, test_size, gap=gap)

    folds = []
    for train_idx, test_idx in splits:
        train_end_ts = instants[int(train_idx[-1])]
        test_start_ts = instants[int(test_idx[0])]
        test_end_ts = instants[int(test_idx[-1])]

        # 1. Point-in-time pair discovery on training block only
        train_dates = [instants[int(i)] for i in train_idx]
        train_data = batch.frame.loc[batch.frame.timestamp.isin(train_dates)]
        candidates = discover_pairs(
            train_data,
            as_of=train_end_ts,
            lookback=min(len(train_dates), train_size),
            min_correlation=min_correlation,
            max_coint_pvalue=max_coint_pvalue,
            max_half_life=max_half_life,
        )

        test_dates = [instants[int(i)] for i in test_idx]
        test_frame = (
            batch.frame.loc[batch.frame.timestamp.isin(test_dates)]
            .sort_values(["instrument", "timestamp"])
            .reset_index(drop=True)
        )
        test_batch = DataBatch(test_frame, batch.provenance)

        fold_record: dict[str, Any] = {
            "train_end": train_end_ts.isoformat(),
            "test_start": test_start_ts.isoformat(),
            "test_end": test_end_ts.isoformat(),
            "pairs_discovered": [
                {
                    "asset_a": c.asset_a,
                    "asset_b": c.asset_b,
                    "correlation": c.correlation,
                    "coint_pvalue": c.coint_pvalue,
                    "hedge_ratio": c.hedge_ratio,
                    "half_life": c.half_life,
                }
                for c in candidates
            ],
        }

        # 2. Backtest the top pair out-of-sample if one was discovered
        if candidates:
            best = candidates[0]
            strat = BasicPairsTradingStrategy(
                asset_a=best.asset_a,
                asset_b=best.asset_b,
                hedge_ratio=best.hedge_ratio,
                intercept=best.intercept,
                lookback=min(10, test_size // 2),
                target_weight=0.2,
            )
            engine = BacktestEngine(
                SimulationConfig(initial_cash=100_000.0),
                CostSchedule.synthetic_example(),
                RiskLimits(max_position_weight=1.0, max_gross_exposure=1.0, max_net_exposure=1.0),
            )
            sim_res = engine.run(test_batch, strat)
            fold_record["metrics"] = performance_report(sim_res)
        else:
            fold_record["metrics"] = {"status": "NO_COINTEGRATED_PAIRS_DISCOVERED"}

        folds.append(fold_record)

    return {
        "selection": "WALK_FORWARD_COINTEGRATION_SELECTION",
        "gap": gap,
        "folds": folds,
        "limitations": [
            "Pairs are selected dynamically per training block using only in-sample data",
            "Out-of-sample blocks start flat and do not borrow future observations",
            "Long-only cash equity engine is used for OOS evaluation; short leg is unhedged cash hold",
        ],
    }


def parameter_sensitivity_stat_arb(
    prices_a: pd.Series,
    prices_b: pd.Series,
    entry_z_grid: list[float],
    exit_z_grid: list[float],
    lookback: int = 20,
    hedge_ratio: float = 1.0,
) -> pd.DataFrame:
    """Evaluate grid of entry and exit z-score thresholds on long-short spread."""
    records = []
    for entry_z in entry_z_grid:
        for exit_z in exit_z_grid:
            if exit_z >= entry_z:
                continue
            sim = ResearchPairsSimulator(
                initial_cash=100_000.0,
                lookback=lookback,
                entry_z=entry_z,
                exit_z=exit_z,
            )
            res = sim.run(prices_a, prices_b, hedge_ratio=hedge_ratio)
            records.append(
                {
                    "entry_z": entry_z,
                    "exit_z": exit_z,
                    "gross_pnl": res["gross_pnl"],
                    "borrow_fees": res["borrow_fees"],
                    "transaction_costs": res["transaction_costs"],
                    "net_pnl": res["net_pnl"],
                    "sharpe": res["sharpe"],
                    "max_drawdown": res["max_drawdown"],
                }
            )
    return pd.DataFrame(records)


def capacity_and_liquidity_diagnostics(
    trade_notionals: list[float],
    volumes: pd.Series,
    prices: pd.Series,
    max_participation_pct: float = 0.05,
) -> dict[str, Any]:
    """Assess whether trading volume or rebalance notionals exceed market capacity."""
    if not isinstance(volumes, pd.Series) or not isinstance(prices, pd.Series):
        raise ValueError("volumes and prices must be pandas Series")
    if not 0 < max_participation_pct <= 1.0:
        raise ValueError("max_participation_pct must be in (0, 1]")

    daily_notional = (volumes * prices).dropna()
    if daily_notional.empty:
        raise ValueError("No overlapping volume/price observations")

    adv_notional = float(daily_notional.mean())
    max_rec_notional = adv_notional * max_participation_pct

    breaches = sum(1 for notional in trade_notionals if notional > max_rec_notional)
    max_trade = max(trade_notionals) if trade_notionals else 0.0

    return {
        "avg_daily_volume_notional": adv_notional,
        "max_recommended_trade_notional": max_rec_notional,
        "max_participation_pct": max_participation_pct,
        "max_trade_notional": max_trade,
        "total_trades_checked": len(trade_notionals),
        "breaches": breaches,
        "capacity_verdict": "ADEQUATE" if breaches == 0 else "EXCEEDS_CAPACITY_LIMITS",
    }
