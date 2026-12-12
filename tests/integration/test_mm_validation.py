"""Offline evaluation/report integration: synthetic evidence, never trading edge."""

import json
from hashlib import sha256

import pytest

from quantum.strategies.market_making.models import MMConfig, Scenario
from quantum.strategies.market_making.scenarios import generate_scenario


def test_policy_comparison_replays_identical_tape_costs_seed():
    from quantum.strategies.market_making.validation import compare_policies

    tape = generate_scenario(Scenario(steps=12, seed=19))
    config = MMConfig(seed=7)
    policies = ("fixed", "inventory", "microprice")
    first = compare_policies(tape, config, policies)
    assert first == compare_policies(tape, config, policies)
    digest = (
        "v1_" + sha256("\n".join(e.model_dump_json() for e in tape.events).encode()).hexdigest()
    )
    assert [r["parameters"]["policy"] for r in first] == list(policies)
    for report in first:
        assert report["dataset_version"] == digest
        assert report["synthetic"] is True
        assert report["result_class"] == "SYNTHETIC_SIMULATION"
        assert report["parameters"]["seed"] == 7
        assert report["parameters"]["maker_bps"] == "1"
        assert report["validation"]["parameter_selection"] == "NONE_FIXED_PREDECLARED"
    json.dumps(first, allow_nan=False)


def test_walk_forward_snapshot_bounds_are_disjoint_and_holdout_is_untuned():
    from quantum.strategies.market_making.validation import walk_forward

    tape = generate_scenario(Scenario(steps=24))
    result = walk_forward(tape, MMConfig(), train_steps=8, test_steps=4, gap_steps=2)
    assert result["parameter_selection"] == "NONE_FIXED_PREDECLARED"
    assert result["synthetic"] is True
    assert len(result["folds"]) == 3
    used = set()
    for fold in result["folds"]:
        train, test = fold["train_bounds"], fold["test_bounds"]
        assert train["snapshot_end_exclusive"] + 2 == test["snapshot_start"]
        assert train["event_end_exclusive"] <= test["event_start"]
        indices = set(range(test["snapshot_start"], test["snapshot_end_exclusive"]))
        assert not indices & used
        used |= indices
        assert fold["report"]["synthetic"] is True
        assert fold["report"]["validation"]["out_of_sample"] is True
        assert train["snapshot_end_exclusive"] <= result["final_holdout"]["snapshot_start"]
    assert result["folds"][-1]["is_final_holdout"] is True
    assert result["unused_tail_snapshots"] == 2


@pytest.mark.parametrize(
    "train,test,gap", [(0, 4, 1), (4, 0, 1), (4, 4, -1), (20, 20, 0), (True, 4, 0)]
)
def test_walk_forward_rejects_invalid_folds(train, test, gap):
    from quantum.strategies.market_making.validation import walk_forward

    tape = generate_scenario(Scenario(steps=12))
    with pytest.raises(ValueError, match="fold|steps|gap"):
        walk_forward(tape, MMConfig(), train_steps=train, test_steps=test, gap_steps=gap)


def test_stress_suite_predeclares_grid_and_independent_holdout_seeds():
    from quantum.strategies.market_making.validation import stress_suite

    result = stress_suite(
        MMConfig(),
        steps=8,
        policies=("fixed",),
        seeds=(11, 12),
        holdout_seeds=(21, 22),
        scenarios=("balanced", "jump"),
    )
    assert result["parameter_selection"] == "NONE_FIXED_PREDECLARED"
    assert result["plan"]["train_seeds"] == [11, 12]
    assert result["plan"]["holdout_seeds"] == [21, 22]
    assert {r["seed"] for r in result["monte_carlo"]["train"]} == {11, 12}
    assert {r["seed"] for r in result["monte_carlo"]["holdout"]} == {21, 22}
    assert {r["axis"] for r in result["sensitivity"]} >= {
        "queue",
        "latency",
        "volatility",
        "inventory",
        "fees",
        "fill_mode",
    }
    assert len(result["scenario_reports"]) == 4
    assert result["probability_reliability"]["status"] == "UNSUPPORTED"
    assert "winner" not in result
    assert result == stress_suite(
        MMConfig(),
        steps=8,
        policies=("fixed",),
        seeds=(11, 12),
        holdout_seeds=(21, 22),
        scenarios=("balanced", "jump"),
    )
    with pytest.raises(ValueError, match="disjoint"):
        stress_suite(MMConfig(), steps=8, seeds=(11,), holdout_seeds=(11,))


def test_demo_artifacts_are_readable_and_every_run_is_persisted(tmp_path):
    import csv

    from quantum.research.experiments import ExperimentTracker
    from quantum.strategies.market_making.reporting import run_demo

    output = tmp_path / "demo"
    report = run_demo(output, steps=12, seed=42)
    assert json.loads((output / "report.json").read_text()) == report
    assert len(report["comparison"]) >= 3
    assert set(report["stress"]["plan"]["train_seeds"]).isdisjoint(
        report["stress"]["plan"]["holdout_seeds"]
    )
    tracker = ExperimentTracker(output / "experiments.sqlite")
    records = tracker.list_runs()
    assert len(records) == len(report["experiment_ids"])
    assert {r["run_id"] for r in records} == set(report["experiment_ids"])
    for record in records:
        assert tracker.get(record["run_id"]) == record
        experiment = record["experiment"]
        assert record["status"] == "COMPLETED"
        assert experiment["code_version"].startswith("source-sha256:")
        assert experiment["result_class"] == "SYNTHETIC_SIMULATION"
        assert experiment["dataset_version"] == experiment["results"]["dataset_version"]
        dataset = output / "datasets" / f"{experiment['dataset_version']}.jsonl"
        assert "v1_" + sha256(dataset.read_bytes()).hexdigest() == experiment["dataset_version"]
    assert any(r["experiment"]["validation"]["phase"] == "holdout" for r in records)
    for name in ["quotes", "fills", "inventory", "pnl", "drawdown"]:
        with (output / f"{name}.csv").open(newline="") as stream:
            reader = csv.DictReader(stream)
            assert "run_id" in reader.fieldnames
            rows = list(reader)
            if name != "fills":
                assert rows
    html = (output / "report.html").read_text()
    assert "<svg" in html
    assert "<script" not in html
    assert "https://" not in html
    assert "SYNTHETIC_SIMULATION" in html
    original = (output / "report.json").read_bytes()
    with pytest.raises(FileExistsError, match="exists|overwrite"):
        run_demo(output, steps=12, seed=42)
    assert (output / "report.json").read_bytes() == original


def test_html_escapes_content_without_external_dependencies():
    from quantum.strategies.market_making.reporting import render_html

    html = render_html({"limitations": ['<script>alert("x")</script>'], "runs": []})
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "<svg" in html


def test_demo_records_failed_attempt_and_reads_back_exact_target(tmp_path, monkeypatch):
    from quantum.research.experiments import ExperimentTracker
    from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator
    from quantum.strategies.market_making.reporting import run_demo

    def fail(self, tape):
        raise RuntimeError("injected simulation failure")

    monkeypatch.setattr(MarketMakingSimulator, "run", fail)
    output = tmp_path / "failed"
    with pytest.raises(RuntimeError, match="injected simulation failure"):
        run_demo(output, steps=8)
    tracker = ExperimentTracker(output / "experiments.sqlite")
    records = tracker.list_runs()
    assert len(records) == 1
    record = tracker.get(records[0]["run_id"])
    assert record["status"] == "FAILED"
    assert "injected simulation failure" in record["error"]
    tape = generate_scenario(Scenario(steps=8, seed=42))
    assert record["experiment"]["dataset_version"] == tape.dataset_version
    assert not (output / "report.json").exists()


def test_comparison_revalidates_model_copy_and_policy_list():
    from quantum.strategies.market_making.validation import compare_policies

    tape = generate_scenario(Scenario(steps=4))
    with pytest.raises(ValueError):
        compare_policies(tape, MMConfig().model_copy(update={"inventory_limit": -1}))
    for policies in [(), ("fixed", "fixed"), ("not_a_policy",)]:
        with pytest.raises(ValueError):
            compare_policies(tape, MMConfig(), policies)
