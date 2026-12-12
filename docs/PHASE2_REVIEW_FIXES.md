# Phase 2 review fixes: strategy batches and research metadata

## Bounded changes

- `src/quantum/strategies/base.py`: stage new decision keys, the next order sequence and constructed orders locally. Commit decision keys and the sequence only after the entire batch succeeds. A later sizing/order-validation exception cannot consume an earlier decision or order ID.
- Preserve first-decision-wins duplicate handling both within a successful batch and across successful calls. A failed batch does not roll back prior successful calls. Successful zero-delta decisions remain idempotent without consuming order IDs.
- `src/quantum/research/runner.py`: persist the instantiated mean-reversion strategy's `entry_z` alongside `lookback` and `target_weight`. Momentum parameters and the public runner signature are unchanged.
- `tests/regression/test_strategy_atomic_batch.py`: failed-batch state snapshots, exact retry orders (ID, quantity and remaining fields), prior-success preservation, intra-batch duplicates, zero-delta decisions, contiguous IDs, and persisted parameters for both baselines.

No SDK lifecycle changes, live execution, commits or staging were performed for this fix.

## Executed red/green evidence

All commands used `D:/Hermes/quantum/.venv/Scripts/python.exe` (Python 3.11.6), from `D:/Hermes/quantum`.

| Gate | Pytest selection | Actual result |
| --- | --- | --- |
| Existing strategy/runner baseline | Strategy SDK and baselines; research runner, backtest runner and engine integrations | 24 passed |
| Atomicity RED | `tests/regression/test_strategy_atomic_batch.py -q` before the strategy fix | 5 failed, 1 passed; failed snapshots showed consumed `_decisions` and, for nonzero orders, advanced `_sequence` |
| Atomicity GREEN | Regression file plus strategy SDK and baseline units | 14 passed |
| Metadata RED | `tests/regression/test_strategy_atomic_batch.py -k research -q` before the runner fix | 1 failed, 1 passed, 6 deselected; persisted mean-reversion parameters lacked `entry_z`, while momentum passed |
| Combined targeted GREEN | Command below | 53 passed |
| Full-suite check | `tests/ -q` | 387 passed, 2 failed outside this change's owned files |
| Scoped lint | `-m ruff check src/quantum/strategies/base.py src/quantum/research/runner.py tests/regression/test_strategy_atomic_batch.py` | All checks passed |

Combined targeted command:

```bash
D:/Hermes/quantum/.venv/Scripts/python.exe -m pytest \
  tests/unit/test_strategy_sdk.py \
  tests/unit/test_strategy_baselines.py \
  tests/unit/test_research_features.py \
  tests/unit/test_research_statistics.py \
  tests/unit/test_experiments.py \
  tests/integration/test_research_runner.py \
  tests/integration/test_backtest_runner.py \
  tests/integration/test_backtest_engine.py \
  tests/regression/test_strategy_atomic_batch.py -q
```

Console logs were retained in Hermes's scratch directory as `phase2-strategy-atomic-red.log`, `phase2-strategy-atomic-green.log`, `phase2-research-parameters-red.log`, `phase2-strategy-research-targeted-green.log` and `phase2-strategy-review-full-green.log`.

## Parent integration verification

Parent reran atomic regressions plus SDK/baseline/research integration: **18 passed in 5.48s**. Ruff lint passed. Format check found one regression file unformatted (the earlier child summary did not establish format success); parent formatted it, reran **8 dedicated regressions passed in 2.89s**, then all three scoped files passed format check. Corrective independent review is pending. Concurrent data precision regressions remain owned by the separate Phase 1 corrective task.

## Corrective independent review

A separate read-only reviewer approved the **bounded atomic-batch and explicit-metadata corrections**, not the whole platform. It independently reproduced failed-batch rollback, exact retry ID/quantity, preservation of prior successful decisions, duplicate behavior, and a later Order-construction exception. It ran dedicated/SDK/baseline/research/failure suites: **20 passed in 8.09s**, plus scoped Ruff lint and format passed. No repository edits or commit were made by the reviewer. Original broader Phase 2 review identified only this blocker; data and controller acceptance remain separate.

## Outstanding scope and limitations

The full-suite check encountered two failures in concurrently edited data tests: `tests/regression/test_data_review_regressions.py::test_split_action_model_refuses_implicit_numeric_epoch_conversion[effective_at]` and `[known_at]`. Both accepted a numeric epoch rather than raising `ValueError`; their data-model implementation is outside this fix's ownership and was not changed here.

Atomicity here concerns exception-safe order-intention generation in the existing sequential SDK. It does not add cross-thread synchronization, execution rollback, order reservation or risk enforcement. Dataset/results tests use synthetic data and establish no trading edge. This targeted fix does not declare the parent Phase 2 milestone closed.
