"""Standalone synthetic reports and append-only, read-back-verified experiments."""

import csv
import json
import math
from decimal import Decimal
from html import escape
from pathlib import Path

from quantum.research.experiments import Experiment, ExperimentTracker
from quantum.research.runner import source_version

from .models import MMConfig, Scenario
from .scenarios import SyntheticTape, generate_scenario
from .validation import compare_policies, stress_suite

LIMITATIONS = [
    "SYNTHETIC_SIMULATION only: toy data and hypothetical returns do not establish real profitability.",
    "Long-only funded inventory; no shorting, financing, broker connection or live execution.",
    "Queue priority is approximate; conditional fill probabilities are not calibrated exchange probabilities.",
    "Fixed predeclared parameters and independent seeds, not highest-P&L model selection.",
    "Fictional fees, fixed configured volatility; no verified Indian statutory charges or NSE calibration.",
]


def render_html(report: dict) -> str:
    """Escape every label; draw static inline SVG without scripts or network assets."""
    sections = []
    runs = report.get("comparison", report.get("runs", []))
    colors = ("#38bdf8", "#a78bfa", "#4ade80", "#fbbf24", "#fb7185")
    for field, title in [
        ("inventory", "Inventory"),
        ("equity", "P&L"),
        ("drawdown", "Drawdown"),
        ("capture", "Cumulative maker fill-to-mid capture"),
        ("adverse", "Adverse selection (1 second, observed horizons only)"),
    ]:
        series = []
        for run in runs:
            points = []
            for point in run.get("curve", []):
                value = float(point.get(field, 0))
                if field == "equity":
                    value -= float(run["parameters"]["initial_cash"])
                if math.isfinite(value):
                    points.append(value)
            if field == "capture":
                points = []
                accumulated = 0.0
                for fill in run.get("fills", []):
                    if fill.get("kind") == "MAKER":
                        sign = 1 if fill["side"] == "BUY" else -1
                        accumulated += (
                            sign
                            * fill["quantity"]
                            * (float(fill["reference_mid"]) - float(fill["price"]))
                        )
                        points.append(accumulated)
            elif field == "adverse":
                points = [
                    float(markout["horizons"]["1.0s"]["adverse_selection"])
                    for markout in run.get("markouts", [])
                    if "adverse_selection" in markout.get("horizons", {}).get("1.0s", {})
                ]
            if points:
                series.append((str(run.get("policy", "policy")), points))
        values = [v for _, points in series for v in points] or [0.0]
        low, high = min(values), max(values)
        span = high - low or 1.0
        paths = []
        for i, (label, points) in enumerate(series):
            coords = " ".join(
                f"{40 + 700 * j / max(1, len(points) - 1):.2f},{220 - 180 * (v - low) / span:.2f}"
                for j, v in enumerate(points)
            )
            color = colors[i % len(colors)]
            paths.append(
                f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2">'
                f"<title>{escape(label)} — {escape(title)}</title></polyline>"
            )
        legends = " | ".join(escape(label) for label, _ in series) or "No observations"
        sections.append(
            f"<h2>{escape(title)}</h2><p>{legends}</p>"
            f'<svg viewBox="0 0 800 260" role="img" aria-label="{escape(title)}">'
            '<path d="M40 30 V220 H750" stroke="#94a3b8" fill="none"/>'
            f'<text x="45" y="20" fill="currentColor">range {low:.6g} to {high:.6g}</text>'
            + "".join(paths)
            + "</svg>"
        )
    limits = "".join(
        f"<li>{escape(str(value))}</li>" for value in report.get("limitations", LIMITATIONS)
    )
    rows = "".join(
        "<tr>"
        + "".join(
            f"<td>{escape(str(value))}</td>"
            for value in (
                run.get("policy", ""),
                run.get("pnl", {}).get("net_pnl", ""),
                run.get("metrics", {}).get("max_drawdown", ""),
                run.get("dataset_version", ""),
            )
        )
        + "</tr>"
        for run in runs
    )
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Synthetic market-making evaluation</title><style>"
        "body{background:#0f172a;color:#e2e8f0;font:16px system-ui;margin:2rem auto;max-width:1100px;padding:1rem}"
        "svg{width:100%;background:#1e293b}td,th{padding:.5rem;border-bottom:1px solid #475569;overflow-wrap:anywhere}"
        "table{width:100%;table-layout:fixed}h1,h2{color:#7dd3fc}</style>"
        "<h1>SYNTHETIC_SIMULATION</h1><p>Predeclared comparison, no fitted model or profitability claim. "
        "Curves use observation index; full timestamps and all runs are in CSV/JSON.</p>"
        "<ul>" + limits + "</ul><table><thead><tr><th>Policy</th><th>Net P&amp;L</th>"
        "<th>Max drawdown</th><th>Dataset</th></tr></thead><tbody>"
        + rows
        + "</tbody></table>"
        + "".join(sections)
        + "</html>"
    )


def _csv(path: Path, rows: list[dict], default_fields: tuple[str, ...]):
    fields = list(dict.fromkeys([*default_fields, *(key for row in rows for key in row)]))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run_demo(output: Path, steps: int = 60, seed: int = 42) -> dict:
    """Create a new report directory; fail rather than overwrite previous evidence.

    Each attempted simulation is immediately journaled, including failure, and
    fetched by its exact run ID. Failures propagate; an incomplete demo is not a
    successful report. The SQLite journal and exact tapes remain for diagnosis.
    """
    output = Path(output)
    if output.exists():
        raise FileExistsError(f"Report output already exists; refusing overwrite: {output}")
    scenario = Scenario(steps=steps, seed=seed)
    config = MMConfig(seed=seed)
    output.mkdir(parents=True, exist_ok=False)
    datasets = output / "datasets"
    datasets.mkdir()
    tracker = ExperimentTracker(output / "experiments.sqlite")
    code, dirty = source_version()
    completed, experiment_ids = [], []

    def record(tape: SyntheticTape, candidate: MMConfig, validation: dict):
        from .execution_simulator import MarketMakingSimulator

        payload = "\n".join(event.model_dump_json() for event in tape.events)
        path = datasets / f"{tape.dataset_version}.jsonl"
        if not path.exists():
            # Binary preserves canonical LF bytes on Windows; hash exact saved events.
            path.write_bytes(payload.encode("utf-8"))
        parameters = candidate.model_dump(mode="json")
        metadata = dict(
            strategy_name=f"market_making:{candidate.policy}",
            code_version=code,
            code_dirty=dirty,
            dataset_version=tape.dataset_version,
            parameters=parameters,
            start=tape.events[0].exchange_timestamp,
            end=tape.events[-1].exchange_timestamp,
            seed=candidate.seed,
            costs={
                key: parameters[key]
                for key in (
                    "maker_bps",
                    "taker_bps",
                    "operational_cost_per_fill",
                    "hedge_slippage_bps",
                )
            },
            result_class="SYNTHETIC_SIMULATION",
            validation=validation,
            notes=" ".join(LIMITATIONS),
        )
        try:
            result = MarketMakingSimulator(candidate).run(tape)
            result["validation"] = dict(validation)
            experiment = Experiment(**metadata, results=result)
        except Exception as exc:
            experiment = Experiment(**metadata, results={})
            key = tracker.record(experiment, status="FAILED", error=f"{type(exc).__name__}: {exc}")
            persisted = tracker.get(key)
            if persisted["status"] != "FAILED" or persisted["experiment"] != experiment.model_dump(
                mode="json"
            ):
                raise OSError(f"Failed experiment readback mismatch: {key}") from exc
            raise
        key = tracker.record(experiment, status="COMPLETED", error=None)
        persisted = tracker.get(key)
        if persisted["status"] != "COMPLETED" or persisted["experiment"] != experiment.model_dump(
            mode="json"
        ):
            raise OSError(f"Experiment readback mismatch: {key}")
        result["run_id"] = key
        completed.append(result)
        experiment_ids.append(key)
        return result

    tape = generate_scenario(scenario)
    comparison = compare_policies(
        tape,
        config,
        ("fixed", "inventory", "ofi"),
        recorder=record,
        validation_context={"phase": "comparison"},
    )
    # Seeds are derived before results and do not overlap, even for unusual user seeds.
    stress = stress_suite(
        config,
        steps=steps,
        seeds=(seed + 1, seed + 2),
        holdout_seeds=(seed + 10001, seed + 10002),
        recorder=record,
    )
    report = {
        "result_class": "SYNTHETIC_SIMULATION",
        "synthetic": True,
        "dataset_version": tape.dataset_version,
        "seed": seed,
        "steps": steps,
        "parameter_selection": "NONE_FIXED_PREDECLARED",
        "comparison": comparison,
        "stress": stress,
        "heldout": stress["monte_carlo"]["holdout"],
        "limitations": LIMITATIONS,
        "experiment_ids": experiment_ids,
        "experiment_store": "experiments.sqlite",
        "code_version": code,
        "code_dirty": dirty,
    }
    quote_rows, fill_rows, inventory_rows, pnl_rows, drawdown_rows = [], [], [], [], []
    for run in completed:
        common = {
            "run_id": run["run_id"],
            "policy": run["policy"],
            "dataset_version": run["dataset_version"],
            "phase": run["validation"]["phase"],
        }
        quote_rows.extend({**common, **quote} for quote in run["quotes"])
        fill_rows.extend({**common, **fill} for fill in run["fills"])
        for point in run["curve"]:
            inventory_rows.append(
                {
                    **common,
                    "timestamp": point["timestamp"],
                    "inventory": point["inventory"],
                    "inventory_utilization": point["inventory_utilization"],
                }
            )
            pnl_rows.append(
                {
                    **common,
                    "timestamp": point["timestamp"],
                    "equity": point["equity"],
                    "net_pnl": str(
                        Decimal(point["equity"]) - Decimal(run["parameters"]["initial_cash"])
                    ),
                }
            )
            drawdown_rows.append(
                {**common, "timestamp": point["timestamp"], "drawdown": point["drawdown"]}
            )
    for name, rows, fields in [
        ("quotes", quote_rows, ("run_id", "order_id", "created_at")),
        ("fills", fill_rows, ("run_id", "fill_id", "timestamp")),
        ("inventory", inventory_rows, ("run_id", "timestamp", "inventory")),
        ("pnl", pnl_rows, ("run_id", "timestamp", "net_pnl")),
        ("drawdown", drawdown_rows, ("run_id", "timestamp", "drawdown")),
    ]:
        _csv(output / f"{name}.csv", rows, fields)
    (output / "report.html").write_text(render_html(report), encoding="utf-8")
    (output / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False), encoding="utf-8"
    )
    return report
