"""Disjoint chronological holdouts for fixed baselines, not an optimizer."""

from quantum.analytics.performance import performance_report
from quantum.backtesting.engine import BacktestEngine, SimulationConfig
from quantum.data import DataBatch, validate_bars
from quantum.execution.costs import CostSchedule
from quantum.research.features import chronological_folds, require_research_frame
from quantum.risk.engine import RiskLimits
from quantum.strategies.baselines import TimeSeriesMomentum


def walk_forward(
    batch: DataBatch, lookback: int = 20, train_size: int = 60, test_size: int = 20, gap: int = 1
) -> dict:
    quality = validate_bars(batch)
    if not quality.valid:
        raise ValueError(f"Invalid walk-forward data: {quality.errors}")
    require_research_frame(batch.frame)
    if not batch.provenance.synthetic:
        raise ValueError(
            "Default holdout harness requires synthetic data; supply reviewed costs in a dedicated historical study"
        )
    instants = sorted(batch.frame.timestamp.unique())
    splits = chronological_folds(len(instants), train_size, test_size, gap=gap)
    folds = []
    for train, test in splits:
        dates = [instants[int(index)] for index in test]
        data = DataBatch(
            batch.frame.loc[batch.frame.timestamp.isin(dates)].copy().reset_index(drop=True),
            batch.provenance,
        )
        result = BacktestEngine(
            SimulationConfig(), CostSchedule.synthetic_example(), RiskLimits()
        ).run(data, TimeSeriesMomentum(lookback=lookback))
        folds.append(
            {
                "train_end": instants[int(train[-1])].isoformat(),
                "test_start": dates[0].isoformat(),
                "test_end": dates[-1].isoformat(),
                "metrics": performance_report(result),
            }
        )
    return {
        "selection": "FIXED_PARAMETERS_NO_SEARCH",
        "gap": gap,
        "folds": folds,
        "limitations": [
            "Training blocks are reserved chronology only; no model fitting or selection performed",
            "Every fold starts flat and warms up within its test block, with no borrowed future data",
            "Disjoint synthetic holdouts are not evidence of genuinely unseen real-market edge",
            "No automatic terminal liquidation; fold NAVs are not stitched into an investable portfolio",
        ],
    }
