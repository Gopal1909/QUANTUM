# Phase 2 — Quantitative research

**Status: implemented baseline; original Phase 2 blocker corrected and independently approved on bounded re-review (20 scoped tests passed).** Full platform acceptance still depends on the data/controller correction gates. This is not the entire advanced research catalogue in the product vision.

## Features / files

- `src/quantum/research/statistics.py`: return moments, lagged Pearson autocorrelation, ADF stationarity and Engle–Granger cointegration with exact aligned aware indices. Small, missing, constant or numerically undefined samples fail explicitly instead of being silently dropped.
- `src/quantum/research/features.py`: per-instrument trailing simple return, momentum, sample volatility, z-score; warm-up remains unknown. Expanding chronological folds reserve an explicit purge gap and do not overlap test windows.
- `src/quantum/strategies/base.py`: immutable completed bars/signals, read-only context snapshots and lifecycle callbacks. Strategies emit intentions, receive no broker/risk handle and cannot size old bars as current. Trusted local Python is not a security sandbox.
- `src/quantum/strategies/baselines.py`: fixed long-only momentum and z-score mean-reversion, flat during warm-up; no fitted/profitable model claim.
- `src/quantum/research/experiments.py`: append-only SQLite records for completed and failed experiments, exact dataset version, source SHA-256 plus Git state, seed, parameters, period, costs, validation and notes.
- `src/quantum/research/runner.py`, `src/quantum/cli.py`: offline `research` and `experiments` path, no execution or P&L for signals-only work.
- Tests: strategy SDK/baselines, experiments, statistics, features, research integration and financial-boundary regressions.

## Actual TDD and execution evidence

- Context/model RED: 2 missing-package failures -> GREEN 2 passed.
- Momentum lifecycle RED: missing baseline -> GREEN 3 SDK tests passed.
- Mean-reversion RED: 3 missing-symbol failures -> GREEN 8 SDK/baseline tests passed.
- Experiment tracker RED: 7 missing-module failures -> GREEN 15 combined experiment/strategy tests passed.
- Interrupted child left return-summary/ACF/ADF code and 7 passing tests; provider rate limiting interrupted further work. No feature or review completion was inferred from interruption.
- Cointegration RED: missing function -> GREEN 8 statistics tests passed.
- Features RED: 5 missing-module failures -> GREEN 13 combined features/statistics tests passed.
- Chronological folds RED: missing function -> GREEN 6 feature/fold tests passed.
- Research runner/CLI RED: 2 missing-command/module failures on resumption -> GREEN **2 passed in 6.28s**.
- Integrated suite at the completed research path: **169 passed in 16.44s**. Ruff initially flagged loop lambda captures; arguments were bound explicitly and lint passed.
- Actual CLI against Phase 1 persisted data returned **60 synthetic rows, 50 signals and 50 complete feature rows**, no trading P&L. `quantum experiments` read back run `19c4e00a65d84a06a6054c2e4693b181`, source hash, exact dataset version and matching results.
- Financial-boundary regressions reproduced 4 failures (boolean trigger prices, unitless epoch submission, stale sizing), then **24 passed** in the combined regression/strategy/order suite after fixes.

## Limitations / outstanding

Delayed/revised bars and adjusted-history strategy replay are rejected until a knowledge-time/corporate-action scheduler exists. Calendars/universes are not verified NSE data. Signals-only capital is a context value, not invested funds. Features and folds do not fit or select a model. Descriptive returns refer to synthetic price paths, not strategy earnings. No notebooks server, MLflow service, full regime/structural-break catalogue, cross-sectional universe engine or statistical-arbitrage strategy is claimed implemented.

## Next milestone

Event-driven backtest/accounting/cost path with mandatory risk checks, performance analytics, disjoint holdouts and full acceptance tests. Statistical tests alone do not satisfy subsequent phase gates.

