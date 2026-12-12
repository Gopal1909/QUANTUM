"""One-command offline demonstration, with no overwrite or real trading path."""

import json
from pathlib import Path

from quantum.backtesting.runner import run_backtest
from quantum.backtesting.validation import walk_forward
from quantum.data import DatasetStore, generate_synthetic, validate_bars
from quantum.research.experiments import ExperimentTracker
from quantum.research.runner import run_research


def _save(path: Path, value: dict) -> None:
    payload = json.dumps(value, indent=2, sort_keys=True, allow_nan=False)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(payload)
    restored = json.loads(path.read_text(encoding="utf-8"))
    if restored != value:
        raise ValueError(f"Artifact readback mismatch: {path}")


def run_demo(output: str | Path) -> dict:
    root = Path(output)
    if root.exists():
        raise ValueError("Refusing to overwrite an existing demo directory")
    root.mkdir(parents=True, exist_ok=False)
    batch = generate_synthetic(periods=80, seed=42)
    quality = validate_bars(batch, expected_timestamps=batch.frame.timestamp.unique())
    if not quality.valid:
        raise ValueError(f"Invalid generated fixture: {quality.errors}")
    store = DatasetStore(root / "data")
    version = store.write(batch)
    tracker = ExperimentTracker(root / "experiments.sqlite")
    research = run_research(store, version, tracker, lookback=10, seed=42)
    backtest = run_backtest(store, version, tracker, lookback=10, seed=42)
    holdouts = walk_forward(batch, lookback=5, train_size=30, test_size=10, gap=1)
    _save(root / "research.json", research)
    _save(root / "backtest.json", backtest)
    _save(root / "holdouts.json", holdouts)
    restored = store.read(version)
    if len(restored.frame) != len(batch.frame) or not restored.provenance.synthetic:
        raise ValueError("Stored demo data did not verify")
    for report in (research, backtest):
        saved = tracker.get(report["run_id"])
        if saved["experiment"]["dataset_version"] != version:
            raise ValueError("Experiment target did not verify")
    if tracker.get(backtest["run_id"])["experiment"]["results"]["metrics"] != backtest["metrics"]:
        raise ValueError("Backtest metric readback mismatch")
    summary = {
        "result_class": "SYNTHETIC_SIMULATION",
        "live_execution": "UNAVAILABLE",
        "dataset_version": version,
        "rows": len(restored.frame),
        "research_run_id": research["run_id"],
        "backtest_run_id": backtest["run_id"],
        "signal_count": research["signal_count"],
        "fill_count": len(backtest["fills"]),
        "holdout_folds": len(holdouts["folds"]),
        "net_pnl_synthetic_only": backtest["net_pnl"],
        "verification": "PERSISTED_TARGETS_READ_BACK",
        "output": str(root.resolve()),
        "warning": "Generated data, fictional costs and simulated fills do not establish market profitability",
    }
    _save(root / "summary.json", summary)
    return summary
