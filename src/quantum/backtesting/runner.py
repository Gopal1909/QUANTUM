"""Offline backtest service. Defaults refuse real data with fictional fees."""

from quantum.analytics.performance import performance_report
from quantum.backtesting.engine import BacktestEngine, SimulationConfig
from quantum.data import DatasetStore
from quantum.execution.costs import CostSchedule
from quantum.research.experiments import Experiment, ExperimentTracker
from quantum.research.runner import source_version
from quantum.risk.engine import RiskLimits
from quantum.strategies.baselines import TimeSeriesMomentum, ZScoreMeanReversion


def run_backtest(
    store: DatasetStore,
    version: str,
    tracker: ExperimentTracker,
    strategy_name: str = "momentum",
    lookback: int = 20,
    seed: int = 42,
    config: SimulationConfig | None = None,
    costs: CostSchedule | None = None,
    limits: RiskLimits | None = None,
) -> dict:
    factories = {"momentum": TimeSeriesMomentum, "mean_reversion": ZScoreMeanReversion}
    if strategy_name not in factories:
        raise ValueError("Unknown strategy")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    config = config or SimulationConfig()
    costs = costs or CostSchedule.synthetic_example()
    limits = limits or RiskLimits()
    batch = store.read(version)
    if not batch.provenance.synthetic and costs.synthetic:
        raise ValueError(
            "Real historical data requires an explicit reviewed dated cost schedule; synthetic default refused"
        )
    strategy = factories[strategy_name](lookback=lookback)
    code, dirty = source_version()
    metadata = dict(
        strategy_name=strategy.name,
        code_version=code,
        code_dirty=dirty,
        dataset_version=version,
        parameters={
            "lookback": lookback,
            "simulation": config.model_dump(mode="json"),
            "risk": limits.model_dump(mode="json"),
        },
        start=batch.frame.timestamp.min().to_pydatetime(),
        end=batch.frame.timestamp.max().to_pydatetime(),
        seed=seed,
        costs=costs.model_dump(mode="json"),
        result_class="SYNTHETIC_SIMULATION"
        if batch.provenance.synthetic
        else "HISTORICAL_BACKTEST",
        validation={
            "chronological": True,
            "out_of_sample": False,
            "execution": "NEXT_COMPLETED_CLOSE",
        },
        notes="Fixed, unfitted baseline; historical/synthetic simulation only; terminal holdings not liquidated.",
    )
    try:
        result = BacktestEngine(config, costs, limits).run(batch, strategy)
        result["metrics"] = performance_report(result)
        key = tracker.record(Experiment(**metadata, results=result))
    except Exception as exc:
        tracker.record(
            Experiment(**metadata, results={}),
            status="FAILED",
            error=f"{type(exc).__name__}: {exc}",
        )
        raise
    result["run_id"] = key
    result["dataset_version"] = version
    return result
