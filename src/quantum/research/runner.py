"""Reproducible signals-only research. No fills, execution or implied trading returns."""

import hashlib
import subprocess
from pathlib import Path

from quantum.data import DatasetStore
from quantum.research.experiments import Experiment, ExperimentTracker
from quantum.research.features import causal_features, require_research_frame
from quantum.research.statistics import return_summary
from quantum.strategies.base import MarketBar, StrategyContext
from quantum.strategies.baselines import TimeSeriesMomentum, ZScoreMeanReversion


def source_version() -> tuple[str, bool]:
    """Hash actual source, even in a fresh repository without a HEAD commit."""
    package = Path(__file__).resolve().parents[1]
    root = package.parents[1]
    digest = hashlib.sha256()
    for path in sorted(package.rglob("*.py")):
        digest.update(path.relative_to(package).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    try:
        revision = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=10,
        )
        status = subprocess.run(
            ["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, timeout=10
        )
        git_id = revision.stdout.strip() if revision.returncode == 0 else "UNCOMMITTED"
        dirty = status.returncode != 0 or bool(status.stdout.strip()) or revision.returncode != 0
    except (OSError, subprocess.TimeoutExpired):
        git_id, dirty = "UNAVAILABLE", True
    return f"source-sha256:{digest.hexdigest()};git:{git_id}", dirty


def run_research(
    store: DatasetStore,
    version: str,
    tracker: ExperimentTracker,
    strategy_name: str = "momentum",
    lookback: int = 20,
    seed: int = 42,
) -> dict:
    factories = {"momentum": TimeSeriesMomentum, "mean_reversion": ZScoreMeanReversion}
    if strategy_name not in factories:
        raise ValueError(f"Unknown baseline strategy: {strategy_name}")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    batch = store.read(version)
    if batch.provenance.price_basis != "raw":
        raise ValueError("Adjusted research requires a dedicated causal corporate-action scheduler")
    require_research_frame(batch.frame)
    feature_frame = causal_features(batch.frame, lookback)
    strategy = factories[strategy_name](lookback=lookback)
    parameters = {"lookback": lookback, "target_weight": strategy.target_weight}
    if isinstance(strategy, ZScoreMeanReversion):
        parameters["entry_z"] = strategy.entry_z
    code, dirty = source_version()
    frame = batch.frame
    metadata = dict(
        strategy_name=strategy.name,
        code_version=code,
        code_dirty=dirty,
        dataset_version=version,
        parameters=parameters,
        start=frame.timestamp.min().to_pydatetime(),
        end=frame.timestamp.max().to_pydatetime(),
        seed=seed,
        costs={"status": "NOT_APPLICABLE_SIGNALS_ONLY"},
        result_class="SYNTHETIC_SIMULATION" if batch.provenance.synthetic else "RESEARCH",
        validation={"chronological": True, "delayed_bars": "REJECTED", "out_of_sample": False},
        notes="Unfitted signals-only baseline. No executed trades, cost-adjusted edge or profitability claim.",
    )
    try:
        statistics = {}
        for instrument, group in frame.groupby("instrument", sort=True):
            prices = group.set_index("timestamp").close
            try:
                statistics[instrument] = return_summary(prices)
            except ValueError as exc:
                statistics[instrument] = {"status": "UNDEFINED", "reason": str(exc)}
        count = 0
        strategy.initialize(
            StrategyContext(as_of=metadata["start"], cash=1_000_000, equity=1_000_000, positions={})
        )
        for instant, group in frame.sort_values(["timestamp", "instrument"]).groupby(
            "timestamp", sort=True
        ):
            for row in group.to_dict("records"):
                strategy.on_market_data(MarketBar.model_validate(row))
            context = StrategyContext(
                as_of=instant.to_pydatetime(), cash=1_000_000, equity=1_000_000, positions={}
            )
            count += len(strategy.generate_signals(context))
        results = {
            "evaluation": "SIGNALS_ONLY_NO_EXECUTION",
            "rows": len(frame),
            "signal_count": count,
            "complete_feature_rows": int(
                feature_frame[["momentum", "volatility", "zscore"]].notna().all(axis=1).sum()
            ),
            "statistics": statistics,
        }
        key = tracker.record(Experiment(**metadata, results=results))
    except Exception as exc:
        tracker.record(
            Experiment(**metadata, results={}),
            status="FAILED",
            error=f"{type(exc).__name__}: {exc}",
        )
        raise
    finally:
        strategy.shutdown()
    return {
        "run_id": key,
        "dataset_version": version,
        "result_class": metadata["result_class"],
        **results,
    }
