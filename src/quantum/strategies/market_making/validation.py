"""Predeclared, fixed-parameter synthetic evaluations; no strategy selection."""

from .models import MMConfig
from .scenarios import SyntheticTape

POLICIES = ("fixed", "inventory", "microprice", "ofi", "avellaneda")


def _config(config: MMConfig, **updates) -> MMConfig:
    # model_copy does not validate; validate BEFORE and AFTER applying updates.
    validated = MMConfig.model_validate(config.model_dump())
    return MMConfig.model_validate({**validated.model_dump(), **updates})


def _policies(policies):
    values = tuple(policies)
    if not values or len(set(values)) != len(values) or any(p not in POLICIES for p in values):
        raise ValueError("policies must be nonempty, unique predeclared policies")
    return values


def compare_policies(
    tape: SyntheticTape,
    config: MMConfig,
    policies=POLICIES,
    *,
    recorder=None,
    validation_context=None,
) -> list[dict]:
    """Replay the identical immutable tape with common execution randomness/costs.

    An optional recorder wraps the actual run, including failures, before returning.
    """
    config = _config(config)
    policies = _policies(policies)
    reports = []
    for policy in policies:
        candidate = _config(config, policy=policy)
        validation = {
            "parameter_selection": "NONE_FIXED_PREDECLARED",
            "out_of_sample": False,
            "common_execution_seed": config.seed,
            **(validation_context or {}),
        }
        if recorder is None:
            from .execution_simulator import MarketMakingSimulator

            report = MarketMakingSimulator(candidate).run(tape)
        else:
            report = recorder(tape, candidate, validation)
        report["validation"] = validation
        reports.append(report)
    return reports


def walk_forward(
    tape: SyntheticTape, config: MMConfig, *, train_steps: int, test_steps: int, gap_steps: int = 1
) -> dict:
    """Rolling snapshot folds, reset accounts, fixed parameters, no training fit.

    Each test starts with an authoritative snapshot, not an arbitrary trade.
    The last complete test is the final holdout and is never used as training.
    Remaining incomplete tail is excluded explicitly, not silently backfilled.
    """
    from quantum.research.microstructure.models import Level2Snapshot

    from .input_validation import validate_tape

    config = _config(config)
    validated_events = validate_tape(tape, config)
    if (
        type(train_steps) is not int
        or train_steps <= 0
        or type(test_steps) is not int
        or test_steps <= 0
        or type(gap_steps) is not int
        or gap_steps < 0
    ):
        raise ValueError("train/test steps must be positive integers; gap nonnegative")
    events = validated_events
    if not events or not isinstance(events[0], Level2Snapshot):
        raise ValueError("fold tape must begin at an authoritative snapshot")
    if any(
        a.exchange_timestamp >= b.exchange_timestamp
        for a, b in zip(events, events[1:], strict=False)
    ):
        raise ValueError("fold events must be strictly chronological")
    boundaries = [i for i, event in enumerate(events) if isinstance(event, Level2Snapshot)]
    count = len(boundaries)
    boundaries.append(len(events))
    starts = list(range(train_steps + gap_steps, count - test_steps + 1, test_steps))
    if not starts:
        raise ValueError("not enough snapshot steps for a complete fold")

    def bounds(start, stop):
        return {
            "snapshot_start": start,
            "snapshot_end_exclusive": stop,
            "event_start": boundaries[start],
            "event_end_exclusive": boundaries[stop],
            "start": events[boundaries[start]].exchange_timestamp.isoformat(),
            "end": events[boundaries[stop] - 1].exchange_timestamp.isoformat(),
        }

    folds = []
    for index, start in enumerate(starts):
        train_end = start - gap_steps
        test = bounds(start, start + test_steps)
        subset = SyntheticTape(
            events[test["event_start"] : test["event_end_exclusive"]],
            tape.name,
            tape.seed,
            tape.synthetic,
        )
        report = compare_policies(subset, config, (config.policy,))[0]
        report["validation"].update(
            out_of_sample=True, training_fit=False, account_reset=True, evidence="SYNTHETIC_ONLY"
        )
        folds.append(
            {
                "fold": index,
                "train_bounds": bounds(train_end - train_steps, train_end),
                "test_bounds": test,
                "is_final_holdout": index == len(starts) - 1,
                "report": report,
            }
        )
    return {
        "result_class": "SYNTHETIC_SIMULATION",
        "synthetic": True,
        "dataset_version": tape.dataset_version,
        "parameter_selection": "NONE_FIXED_PREDECLARED",
        "gap_steps": gap_steps,
        "folds": folds,
        "final_holdout": folds[-1]["test_bounds"],
        "unused_tail_snapshots": count - starts[-1] - test_steps,
    }


def stress_suite(
    config: MMConfig,
    steps: int = 60,
    *,
    policies=("fixed", "inventory", "ofi"),
    seeds=(101, 102),
    holdout_seeds=(10001, 10002),
    scenarios=("balanced", "high_volatility", "withdrawal", "jump"),
    sensitivity=None,
    recorder=None,
) -> dict:
    """Small predeclared grid and independent-seed Monte Carlo, never a winner search.

    Volatility is the quote-model sigma sensitivity; high_volatility independently
    stresses the tape. Monte Carlo labels refer only to independent toy RNG draws.
    """
    from .models import Scenario
    from .scenarios import SCENARIOS, generate_scenario

    config = _config(config)
    policies = _policies(policies)
    seeds, holdout_seeds, scenarios = tuple(seeds), tuple(holdout_seeds), tuple(scenarios)
    for values in (seeds, holdout_seeds):
        if (
            not values
            or len(set(values)) != len(values)
            or any(type(seed) is not int or seed < 0 for seed in values)
        ):
            raise ValueError("seeds must be unique nonnegative integers")
    if set(seeds) & set(holdout_seeds):
        raise ValueError("train and holdout seeds must be disjoint")
    if (
        not scenarios
        or len(set(scenarios)) != len(scenarios)
        or any(s not in SCENARIOS for s in scenarios)
    ):
        raise ValueError("scenarios must be unique declared scenarios")
    Scenario(steps=steps)  # fail before any partial evaluation
    if sensitivity is None:
        sensitivity = {
            "queue": ({"queue_scenario": "optimistic"}, {"queue_scenario": "conservative"}),
            "latency": ({"submission_ms": 0.0}, {"submission_ms": 100.0}),
            "volatility": ({"sigma": 0.05}, {"sigma": 0.3}),
            "inventory": (
                {"initial_inventory": 0, "target_inventory": 0},
                {
                    "initial_inventory": config.inventory_limit,
                    "target_inventory": config.inventory_limit,
                },
            ),
            "fees": ({"maker_bps": "0", "taker_bps": "0"}, {"maker_bps": "5", "taker_bps": "10"}),
            "fill_mode": ({"fill_mode": "queue"}, {"fill_mode": "conditional"}),
        }
    if not sensitivity or any(
        axis not in {"queue", "latency", "volatility", "inventory", "fees", "fill_mode"}
        for axis in sensitivity
    ):
        raise ValueError("sensitivity requires supported declared axes")
    grid = []
    for axis, variants in sensitivity.items():
        if not variants:
            raise ValueError("sensitivity variants cannot be empty")
        for updates in variants:
            grid.append((axis, _config(config, **updates)))
    plan = {
        "policies": list(policies),
        "train_seeds": list(seeds),
        "holdout_seeds": list(holdout_seeds),
        "scenarios": list(scenarios),
        "steps": steps,
        "sensitivity": {
            axis: [c.model_dump(mode="json") for a, c in grid if a == axis] for axis in sensitivity
        },
    }

    def evaluate(name, seed, candidate, phase, selected=policies):
        tape = generate_scenario(Scenario(name=name, seed=seed, steps=steps))
        return compare_policies(
            tape,
            _config(candidate, seed=seed),
            selected,
            recorder=recorder,
            validation_context={
                "phase": phase,
                "out_of_sample": phase == "holdout",
                "training_fit": False,
                "evidence": "SYNTHETIC_ONLY",
            },
        )

    scenario_reports = []
    for name in scenarios:
        for seed in seeds:
            for report in evaluate(name, seed, config, "scenario"):
                scenario_reports.append({"scenario": name, "seed": seed, "report": report})
    monte_carlo = {
        phase: [
            {"seed": seed, "reports": evaluate("balanced", seed, config, phase)} for seed in values
        ]
        for phase, values in (("train", seeds), ("holdout", holdout_seeds))
    }
    sensitivity_reports = []
    for axis, candidate in grid:
        reports = evaluate("balanced", seeds[0], candidate, "sensitivity")
        sensitivity_reports.append(
            {"axis": axis, "parameters": candidate.model_dump(mode="json"), "reports": reports}
        )
    return {
        "result_class": "SYNTHETIC_SIMULATION",
        "synthetic": True,
        "plan": plan,
        "parameter_selection": "NONE_FIXED_PREDECLARED",
        "scenario_reports": scenario_reports,
        "monte_carlo": monte_carlo,
        "sensitivity": sensitivity_reports,
        "probability_reliability": {
            "status": "UNSUPPORTED",
            "reason": "No common, observable prediction/outcome horizon in queue mode; "
            "conditional toy fill probabilities are not calibrated exchange probabilities.",
        },
    }
