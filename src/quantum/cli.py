"""Small CLI; all quantitative and financial logic lives in service modules."""

import argparse
import importlib.metadata
import json
import platform
import sys
from pathlib import Path

from quantum.config import load_config


def _load_batch(args):
    from quantum.data import CSVProvider, ParquetProvider, Provenance

    source = Path(args.path)
    provenance = Provenance.model_validate_json(Path(args.provenance).read_text(encoding="utf-8"))
    provider = ParquetProvider if source.suffix.lower() == ".parquet" else CSVProvider
    return provider(source, provenance, source_timezone=args.source_timezone).load()


def _data_command(args):
    from quantum.data import DatasetStore, generate_synthetic, validate_bars

    if args.command == "synthetic":
        output = Path(args.output)
        metadata = output.with_suffix(".provenance.json")
        if output.exists() or metadata.exists():
            raise ValueError("Refusing to overwrite existing dataset or provenance")
        batch = generate_synthetic(periods=args.periods, seed=args.seed)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8", newline="") as handle:
            batch.frame.to_csv(handle, index=False)
        with metadata.open("x", encoding="utf-8") as handle:
            handle.write(batch.provenance.model_dump_json(indent=2))
        return {
            "output": str(output),
            "provenance": str(metadata),
            "rows": len(batch.frame),
            "synthetic": True,
        }
    if args.command == "datasets":
        return DatasetStore(args.store).list_versions()
    batch = _load_batch(args)
    quality = validate_bars(batch)
    if args.command == "validate":
        return quality.to_dict()
    if not quality.valid:
        raise ValueError(f"Data validation failed: {quality.to_dict()}")
    version = DatasetStore(args.store).write(batch)
    return {"version": version, "rows": len(batch.frame), "synthetic": batch.provenance.synthetic}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="quantum", description="QUANTUM research/simulation only")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="Inspect dependencies and safety status")
    demo = commands.add_parser("demo", help="Offline synthetic data-to-research-to-simulation demo")
    demo.add_argument("--output", required=True)
    check = commands.add_parser("check-config", help="Validate TOML configuration")
    check.add_argument("path")
    synthetic = commands.add_parser(
        "synthetic", help="Write explicitly synthetic demonstration bars"
    )
    synthetic.add_argument("--output", required=True)
    synthetic.add_argument("--periods", type=int, default=60)
    synthetic.add_argument("--seed", type=int, default=42)
    for name in ("validate", "ingest"):
        data = commands.add_parser(name, help=f"{name.title()} local CSV or Parquet bars")
        data.add_argument("path")
        data.add_argument("--provenance", required=True)
        data.add_argument("--source-timezone")
        if name == "ingest":
            data.add_argument("--store", default="data/processed")
    datasets = commands.add_parser("datasets", help="List immutable dataset versions")
    datasets.add_argument("--store", default="data/processed")
    research = commands.add_parser(
        "research", help="Run signals-only causal research; no execution"
    )
    research.add_argument("--store", default="data/processed")
    research.add_argument("--version", required=True)
    research.add_argument("--tracker", default="artifacts/experiments.sqlite")
    research.add_argument("--strategy", choices=["momentum", "mean_reversion"], default="momentum")
    research.add_argument("--lookback", type=int, default=20)
    research.add_argument("--seed", type=int, default=42)
    experiments = commands.add_parser("experiments", help="List persisted research records")
    experiments.add_argument("--tracker", default="artifacts/experiments.sqlite")
    backtest = commands.add_parser(
        "backtest", help="Run completed-close simulation with fictional example fees"
    )
    backtest.add_argument("--store", default="data/processed")
    backtest.add_argument("--version", required=True)
    backtest.add_argument("--tracker", default="artifacts/experiments.sqlite")
    backtest.add_argument("--strategy", choices=["momentum", "mean_reversion"], default="momentum")
    backtest.add_argument("--lookback", type=int, default=20)
    backtest.add_argument("--seed", type=int, default=42)
    walk = commands.add_parser("walk-forward", help="Fixed baseline disjoint synthetic holdouts")
    walk.add_argument("--store", default="data/processed")
    walk.add_argument("--version", required=True)
    walk.add_argument("--lookback", type=int, default=20)
    walk.add_argument("--train-size", type=int, default=60)
    walk.add_argument("--test-size", type=int, default=20)
    walk.add_argument("--gap", type=int, default=1)
    stat_pairs = commands.add_parser(
        "stat-arb-pairs", help="Point-in-time cointegrated pair discovery"
    )
    stat_pairs.add_argument("--store", default="data/processed")
    stat_pairs.add_argument("--version", required=True)
    stat_pairs.add_argument("--as-of")
    stat_pairs.add_argument("--lookback", type=int, default=60)
    stat_pairs.add_argument("--min-correlation", type=float, default=0.6)
    stat_pairs.add_argument("--max-pvalue", type=float, default=0.05)
    stat_walk = commands.add_parser(
        "stat-arb-walk", help="Walk-forward cointegration pair backtesting"
    )
    stat_walk.add_argument("--store", default="data/processed")
    stat_walk.add_argument("--version", required=True)
    stat_walk.add_argument("--train-size", type=int, default=60)
    stat_walk.add_argument("--test-size", type=int, default=20)
    stat_walk.add_argument("--gap", type=int, default=1)
    micro_demo = commands.add_parser(
        "microstructure-demo",
        help="Demonstrate order book reconstruction and microstructure features",
    )
    micro_demo.add_argument("--events", type=int, default=150)
    micro_demo.add_argument("--seed", type=int, default=42)
    maker_demo = commands.add_parser(
        "market-making-demo", help="Synthetic queue/latency market-making research report"
    )
    maker_demo.add_argument("--output", default="artifacts/market-making-demo")
    maker_demo.add_argument("--steps", type=int, default=60)
    maker_demo.add_argument("--seed", type=int, default=42)
    opt_demo = commands.add_parser(
        "options-demo", help="Synthetic options research demonstration report"
    )
    opt_demo.add_argument("--output", default="artifacts/options-demo")
    opt_demo.add_argument("--seed", type=int, default=42)
    ml_demo = commands.add_parser(
        "ml-demo", help="Synthetic quantitative ML research demonstration report"
    )
    ml_demo.add_argument("--output", default="artifacts/ml-demo")
    ml_demo.add_argument("--seed", type=int, default=42)
    paper_demo = commands.add_parser(
        "paper-demo", help="Real-market-data paper trading demonstration report"
    )
    paper_demo.add_argument("--output", default="artifacts/paper-demo")
    paper_demo.add_argument("--steps", type=int, default=40)
    paper_demo.add_argument("--seed", type=int, default=42)

    dash_cmd = commands.add_parser(
        "dashboard", help="Start institutional trading dashboard and API server"
    )
    dash_cmd.add_argument(
        "--host", default="127.0.0.1", help="Host interface to bind (default: 127.0.0.1)"
    )
    dash_cmd.add_argument(
        "--port", type=int, default=8000, help="Port to listen on (default: 8000)"
    )

    pricing = commands.add_parser(
        "options-price", help="European BSM theoretical value, not an execution quote"
    )
    for flag in ("spot", "strike", "time", "rate", "volatility"):
        pricing.add_argument("--" + flag, type=float, required=True)
    pricing.add_argument("--dividend", type=float, default=0.0)
    pricing.add_argument("--type", choices=("CALL", "PUT"), default="CALL", dest="option_type")
    for command, input_name in (("options-iv", "price"), ("options-greeks", "volatility")):
        numeric = commands.add_parser(command, help="European BSM numerical research")
        for flag in ("spot", "strike", "time", "rate", input_name):
            numeric.add_argument("--" + flag, type=float, required=True)
        numeric.add_argument("--dividend", type=float, default=0.0)
        numeric.add_argument("--type", choices=("CALL", "PUT"), default="CALL", dest="option_type")
    args = parser.parse_args(argv)
    try:
        if args.command == "doctor":
            report = {
                "python": platform.python_version(),
                "platform": platform.platform(),
                "live_execution": "UNAVAILABLE",
                "dependencies": {
                    name: importlib.metadata.version(name)
                    for name in ["numpy", "pandas", "pyarrow", "duckdb", "pydantic"]
                },
            }
        elif args.command == "check-config":
            report = load_config(args.path).model_dump(mode="json")
        elif args.command == "demo":
            from quantum.demo import run_demo

            report = run_demo(args.output)
        elif args.command in {"backtest", "walk-forward"}:
            from quantum.data import DatasetStore

            store = DatasetStore(args.store)
            if args.command == "walk-forward":
                from quantum.backtesting.validation import walk_forward

                report = walk_forward(
                    store.read(args.version),
                    lookback=args.lookback,
                    train_size=args.train_size,
                    test_size=args.test_size,
                    gap=args.gap,
                )
            else:
                from quantum.backtesting.runner import run_backtest
                from quantum.research.experiments import ExperimentTracker

                report = run_backtest(
                    store,
                    args.version,
                    ExperimentTracker(args.tracker),
                    strategy_name=args.strategy,
                    lookback=args.lookback,
                    seed=args.seed,
                )
        elif args.command == "stat-arb-pairs":
            from quantum.data import DatasetStore
            from quantum.strategies.stat_arb.discovery import discover_pairs

            batch = DatasetStore(args.store).read(args.version)
            cutoff = args.as_of or batch.frame.timestamp.max()
            candidates = discover_pairs(
                batch.frame,
                as_of=cutoff,
                lookback=args.lookback,
                min_correlation=args.min_correlation,
                max_coint_pvalue=args.max_pvalue,
            )
            report = [c.model_dump(mode="json") for c in candidates]
        elif args.command == "stat-arb-walk":
            from quantum.data import DatasetStore
            from quantum.strategies.stat_arb.validation import walk_forward_stat_arb

            batch = DatasetStore(args.store).read(args.version)
            report = walk_forward_stat_arb(
                batch,
                train_size=args.train_size,
                test_size=args.test_size,
                gap=args.gap,
            )
        elif args.command in {"options-iv", "options-greeks"}:
            if args.command == "options-iv":
                from quantum.research.options.implied_volatility import implied_volatility

                report = implied_volatility(
                    args.price,
                    args.spot,
                    args.strike,
                    args.time,
                    args.rate,
                    args.option_type,
                    args.dividend,
                )
            else:
                from quantum.research.options.greeks import analytic_greeks

                sensitivities = analytic_greeks(
                    args.spot,
                    args.strike,
                    args.time,
                    args.rate,
                    args.volatility,
                    args.option_type,
                    args.dividend,
                )
                report = {
                    **sensitivities,
                    "units": {
                        "delta": "per underlying unit",
                        "gamma": "per underlying unit squared",
                        "theta": "per year of time passage",
                        "vega": "per 1.0 annual volatility",
                        "rho": "per 1.0 annual rate",
                    },
                }
            report.update(
                result_class="MATHEMATICAL_MODEL",
                model="EUROPEAN_BSM",
                live_execution="UNAVAILABLE",
                option_type=args.option_type,
                limitation="Theoretical continuous-yield European model, not an executable quote or trading instruction",
            )
        elif args.command == "options-price":
            from quantum.research.options.pricing import price_bounds, price_breakdown

            report = price_breakdown(
                args.spot,
                args.strike,
                args.time,
                args.rate,
                args.volatility,
                args.option_type,
                args.dividend,
            )
            report.update(
                result_class="MATHEMATICAL_MODEL",
                model="EUROPEAN_BSM",
                live_execution="UNAVAILABLE",
                rate_convention="continuous annual",
                time_unit="years",
                volatility_unit="annual decimal",
                option_type=args.option_type,
                bounds=price_bounds(
                    args.spot, args.strike, args.time, args.rate, args.option_type, args.dividend
                ),
                limitation="Theoretical constant-volatility/continuous-yield model, not an observed market quote or arbitrage evidence",
            )
        elif args.command == "market-making-demo":
            from pathlib import Path

            from quantum.strategies.market_making.reporting import run_demo

            result = run_demo(Path(args.output), steps=args.steps, seed=args.seed)
            report = {
                "synthetic": True,
                "result_class": result["result_class"],
                "output": str(Path(args.output).resolve()),
                "experiment_count": len(result["experiment_ids"]),
                "comparison": [
                    {"policy": r["policy"], "pnl": r["pnl"], "metrics": r["metrics"]}
                    for r in result["comparison"]
                ],
                "limitations": result["limitations"],
            }
        elif args.command == "options-demo":
            from pathlib import Path

            from quantum.research.options.demo import run_options_demo

            report = run_options_demo(Path(args.output), seed=args.seed)
        elif args.command == "ml-demo":
            from pathlib import Path

            from quantum.ml.demo import run_ml_demo

            report = run_ml_demo(Path(args.output), seed=args.seed)
        elif args.command == "paper-demo":
            from pathlib import Path

            from quantum.paper.demo import run_paper_demo

            report = run_paper_demo(Path(args.output), steps=args.steps, seed=args.seed)
        elif args.command == "dashboard":
            import uvicorn

            from quantum.api.app import app

            uvicorn.run(app, host=args.host, port=args.port, log_level="info")
            return 0
        elif args.command == "microstructure-demo":
            from quantum.research.microstructure.runner import analyze_microstructure_stream
            from quantum.research.microstructure.synthetic import generate_synthetic_lob_stream

            stream = generate_synthetic_lob_stream(n_events=args.events, seed=args.seed)
            report = analyze_microstructure_stream(stream)
        elif args.command in {"research", "experiments"}:
            from quantum.research.experiments import ExperimentTracker

            tracker = ExperimentTracker(args.tracker)
            if args.command == "experiments":
                report = tracker.list_runs()
            else:
                from quantum.data import DatasetStore
                from quantum.research.runner import run_research

                report = run_research(
                    DatasetStore(args.store),
                    args.version,
                    tracker,
                    strategy_name=args.strategy,
                    lookback=args.lookback,
                    seed=args.seed,
                )
        else:
            report = _data_command(args)
        print(json.dumps(report, indent=2, allow_nan=False, default=str))
        return 1 if args.command == "validate" and not report["valid"] else 0
    except (ValueError, OSError, importlib.metadata.PackageNotFoundError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
