# Phase 3 — Event-driven simulation baseline

**Status: baseline verified; all six review defects resolved with dedicated regressions (26 controller regressions + 17 analytics regressions pass).** This is a coarse completed-close simulator, not the high-fidelity exchange simulator envisioned for later phases.

## Implemented path / files

- `backtesting/engine.py`: deterministic chronological events, explicit submission/acknowledgement/rejection/partial/final/cancel states, one shared volume budget per instrument/event, configurable observation delays, simulated market/limit/stop handling and adverse spread/slippage/participation impact.
- `execution/costs.py`: immutable versioned date-bounded Decimal charge schedules with separately configured components. Built-in rates are **fictional synthetic examples, not verified Indian rates**. No non-synthetic cost schedule is supported yet.
- `portfolio/accounting.py`: fully funded long-only Decimal cash/quantity/average-cost ledger, exact duplicate-fill handling, conflicting-fill rejection, atomic failed fills, fees separated from realized/unrealized gross P&L.
- `analytics/performance.py`: labelled hypothetical total/annualized returns, Sharpe/Sortino/Calmar when defined, volatility/drawdown, turnover/exposure, observation VaR/ES, seeded IID bootstrap interval. Fill statistics are not mislabelled round-trip trade statistics.
- `backtesting/runner.py`, CLI `backtest`: versioned-data to risk-controlled simulation to SQLite experiment readback. Default service rejects real historical data with fictional costs.
- `backtesting/validation.py`, CLI `walk-forward`: disjoint fixed-parameter synthetic holdouts. Expanding training windows are reserved, but **no model fitting/selection is performed**. Each test window starts flat, warms up within itself and is not stitched into a purported investable curve.

## Execution conventions

Signals use completed bars. An order may execute only at a **later completed close**, not that signal's elapsed open/close. Limit fills require the adversely adjusted close to satisfy the limit. Stops trigger at a completed close and remain triggered thereafter. High/low touches are not used to invent intrabar path or favorable fills. Volume participation is a coarse approximation using the completed interval's volume, not queue priority or proof of executable liquidity.

All instruments must have identical supplied event schedules; missing bars are rejected rather than silently carrying stale held-price marks. Session completeness outside those supplied instants still requires a verified external calendar. Delayed/revised bars, adjusted cash-price history, derivatives, shorting and margin are rejected or unsupported. Orders are cancelled at data end; holdings are not automatically sold. Unrealized marked value is not earned cash.

Gross P&L includes modeled execution friction. Net P&L further deducts transaction charges; reported slippage is an attribution diagnostic, not a second deduction. Charge rounding occurs per component per fill. Source/period/parameters/costs/risk limits are stored with experiments.

## Actual tests so far

- Engine behavior tests were written/run RED for a missing engine before implementation.
- Runner/holdout RED: 2 missing-command/module failures.
- Parent actual combined engine/runner rerun: **14 passed in 4.55s** (next-event causality, partial fills, limit/stop, determinism, cancel, sticky kill/disconnect, missing-symbol schedule, duplicate ID, future perturbation, daily loss cancellation, callback shutdown, CLI persistence and disjoint holdouts).
- Actual integrated project suite at this point: **295 passed in 20.27s**. Cost/accounting child findings were independently rerun by the parent: **89 passed in 1.15s** with scoped lint/format clean. The following full Ruff gate initially failed only on scan-utility import ordering; no all-gates success was inferred from pytest alone.
- One-command demo added with RED missing-command test -> **1 passed in 6.80s**. `quantum demo --output artifacts/verified-demo-01` actually produced **160 synthetic rows, 140 signals, 67 simulated fills and four holdout folds**, saved JSON reports and read back exact dataset/experiment metrics.
- Performance targeted tests: **3 passed**. Ledger/cost implementation evidence is maintained separately by its implementer in ACCOUNTING.md; parent integrated their actual current code in the 295-test run.

## Known gaps / next work

No real Indian schedule, verified market data, funding/settlement constraints, financing, OMS recovery, broker transport, exchange latency, queue/auction/book simulation, fitted walk-forward model selection, benchmark service, trade-matching win rates or high-fidelity market impact. Parameter stability, regime comparisons, Monte Carlo trade-sequence analysis and advanced analytics remain separate milestones. Do not mark the whole requested professional-backtesting phase complete based only on this baseline.
