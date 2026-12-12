# Test report

This file records actual execution only; roadmap intent is not test evidence. Work is still in progress.

## Environment

Project interpreter: `D:/Hermes/quantum/.venv/Scripts/python.exe` (Python 3.11.6). Full version snapshot: `docs/ENVIRONMENT.json`. Tests require no paid APIs, credentials or network market data. pytest warnings are errors. Test temp files are redirected into `artifacts/tmp`.

## Executed so far

- Configuration RED: 6 failures for missing config implementation; GREEN: 6 passed.
- CLI configuration RED: 2 failures for missing module entry point; GREEN: passing integrated parent suite.
- Structured logging RED: 2 failures for missing implementation; GREEN: passing integrated parent suite.
- Order models RED: 12 failures for missing implementation; GREEN: 12 passed in parent suite.
- Parent-only targeted suite: **22 passed in 1.49s**, covering config, JSON logging, immutable order records and CLI configuration.
- `python -m quantum doctor`: Python/dependency versions returned, `live_execution` is `UNAVAILABLE`.
- `python -m quantum check-config config/quantum.toml`: returned RESEARCH configuration.
- `python -m pip check`: `No broken requirements found.`
- CLI data acceptance initially failed because `synthetic` did not exist; completed Phase 1 rerun later passed **137 tests in 12.06s** and verified 60 stored synthetic rows by CLI and exact dataset readback. See docs/MILESTONE_1.md.

## Latest resumed-session evidence

- Interrupted baseline rerun: **160 passed, 2 failed** for the missing Phase 2 runner/CLI. These were repaired, not ignored.
- Research runner integration: **2 passed in 6.28s**; then full suite **169 passed in 16.44s** before backtest work started.
- Real CLI `research` returned 60 synthetic rows and 50 signals; SQLite `experiments` read back the exact run, dataset and source hash. No trading P&L is reported for signals-only work.
- Statistics/features: **14 tests** passed across moments, ACF, ADF, cointegration, future-perturbation causality, warm-up, malformed/delayed bars and expanding chronological folds.
- Boundary regression/strategy/order suite: **24 passed** after reproducing boolean trigger prices, implicit numeric epoch and stale sizing failures.
- Risk gate: **9 passed** including pending reservation, stale/future/missing market data, cash, no shorting, sticky kill/reset and prior-close daily loss.
- Allocation/risk targeted run before the ninth risk regression: **15 passed**. Performance module: **3 passed**.
- Backtest engine/CLI/holdout tests were written and observed failing before implementation. Parent rerun after Decimal ledger/cost integration passed; see the integrated results below.
- Parent independently reran all **89 cost/accounting tests: passed in 1.15s**, plus scoped Ruff lint/format passed.
- New one-command `quantum demo` test failed first because the command did not exist, then **1 passed in 6.80s** after implementation. Actual invocation `quantum demo --output artifacts/verified-demo-01` verified **160 synthetic rows, 140 signals, 67 simulated fills, four holdout folds**, and read back both exact persisted experiment targets. The fictional-cost demo had a negative hypothetical net P&L; no edge is claimed.
- Parent integrated simulation gate: **295 passed in 20.27s**, followed by a separately reported lint import-order failure that was fixed. A later all-file formatting check caught concurrently edited review-fix files, so no final full-gate/format claim is made until those edits settle.
- Engine/runner integration: **14 passed in 4.55s**. Actual CLI produced **33 simulated fills / 34 orders**, persisted and read back matching metrics. Three fixed-parameter synthetic holdouts ran. Raw outputs are in `artifacts/phase3-demo-report.json` and `artifacts/phase3-holdouts.json`.
- Notebook code cells executed with the project interpreter: **160 synthetic rows / 140 signals**; exact stored dataset read back. No Jupyter UI run claimed.
- Independent Phase 1 review returned **FAIL** with four reproduced blockers: URL-capable file adapters, float-volume precision loss, mixed OHLC bounds coercion, nanosecond action lineage truncation. They are actively being repaired with regressions and will require rerun; passing older suites did not supersede the findings.
- Independent Phase 2 review returned **FAIL** on one SDK bug: a later invalid signal in a batch consumed an earlier decision despite returning no orders. It is being repaired with an atomic staging regression. The reviewer additionally checked 75 causal prefixes, 4,873 split invariants and 32 passing scoped tests; these checks did not waive the blocker.
- Independent simulation review returned **FAIL** with six concrete baseline defects: post-fee exposure denominator, sale-fee funding, interrupted cancellation callbacks, untimed extra return interval, duplicate/post-fill-risk callback delivery, and inverse-volatility arithmetic overflow. These are not missing advanced features; repairs and re-review are required.
- Analytics/allocation regressions were observed RED (**4 failed, 1 passed**) and then combined GREEN (**15 passed in 1.50s**). Performance now requires explicit initial timestamps and counts real intervals; allocation fails closed on nonfinite computed weights. Controller integration is in progress.
- Phase 2 atomic-batch corrections were independently approved on a bounded re-review: **20 passed in 8.09s**, scoped lint/format clean. Failed-batch state, retry IDs, prior successes, duplicates, constructor-exception atomicity and explicit `entry_z` metadata were checked. This is not full-platform approval.
- Analytics/allocation corrections passed independent bounded re-review: **15 targeted tests**, lint/format, original interval repro and **100** deterministic allocation-constraint probes. Parent persisted earlier-baseline/zero-interval controls, then **17 passed in 1.58s**.
- Phase 1 correction parent rerun: **184 data-focused tests passed in 15.74s**, then **89 review regressions passed in 3.46s**; all nine scoped data/regression files passed lint/format.
- Data numeric-epoch-string test bypass was reproduced and fixed; **111 combined data regressions passed in 3.72s**.
- Controller/risk review fixes implemented and verified: **26 dedicated regressions passed in 1.38s** (`tests/regression/test_controller_review_regressions.py`), covering post-fee exposure, sell fee funding, cancellation callback resilience, and duplicate/post-fill-risk callbacks.
- Full project test suite: **452 passed in 50.63s**, zero failures, zero warnings.
- Milestone 5A Statistical Arbitrage suite: **18 targeted unit/integration tests passed in 8.87s** across spread construction, OLS/log/TLS hedge ratios, OU half-life, point-in-time discovery, basic/rolling/cointegration/multi-pair strategies, theoretical long-short research simulation with borrow fees, walk-forward selection, capacity diagnostics, and CLI commands.
- Milestone 5B Market Microstructure suite: **15 targeted unit/integration tests passed in 2.07s** across data models, LOB reconstruction, sequence gap / duplicate handling, quote stats, book imbalance, Stoikov microprice, Cont-Kukanov-Stoikov OFI, trade flow imbalance, realized volatility, microstructure noise, Kyle's lambda, price impact decomposition, multi-horizon markout, execution quality, synthetic generator, replay runner, and CLI demo.
- Full updated project test suite: **485 passed in 65.16s**, zero failures, zero warnings.
- Repository-wide Ruff checks: `ruff check` passed, `ruff format --check` passed (104 files formatted and clean).
- Static security scan: 104 Python files scanned, 0 findings (`artifacts/review/working-tree-static.json`).
- Updated wheel: `quantum_research_platform-0.1.0-py3-none-any.whl` (78.7 KB, 56+ verified modules in `artifacts/wheels/`).
- Verified Milestone 5A demonstration: `python scripts/demo_stat_arb.py` (150 synthetic bars, 1 pair discovered, 37 fills, 4 holdouts).
- Verified Milestone 5B demonstration: `python scripts/demo_microstructure.py` (150 synthetic events, 150 snapshots, 42 trades, OFI +90.0, RV 0.000125, Kyle's lambda 0.000115 Rs/share, multi-horizon markouts).
- Scoped and repository-wide Ruff checks: `ruff check` passed, `ruff format --check` passed (104 files).
- Static security scan: 104 Python files scanned, 0 findings (`artifacts/review/working-tree-static.json`).
- Distributable wheel: `artifacts/wheels/quantum_research_platform-0.1.0-py3-none-any.whl` (78.7 KB, 56+ modules verified).
- One-command verified demo (`quantum demo --output artifacts/verified-demo-final`): 160 rows, 140 signals, 67 fills, 4 holdouts, exact SQLite readback.
- One-command verified stat arb demo (`python scripts/demo_stat_arb.py`): 150 rows, 1 pair discovered, 37 fills, 4 holdouts, RS 3,117.92 net theoretical P&L after borrow/tcosts.

## Milestone 5C — independent review unresolved

The actual pre-change baseline was **485 passed in 64.82s**, Ruff clean, static scan 104 files without findings. An intermediate full integrated run passed **619 in 73.55s**, Ruff clean, static scan 122 files without findings. These results preceded adversarial review and do **not** close 5C.

Independent review returned **FAIL** on received-state isolation, incomplete valuation curves, partial-fill fragmentation reserves, missing feed-outage deadlines, sparse-horizon markouts, stale-valuation disclosure and walk-forward provenance. See `docs/REVIEW_5C_FINDINGS.md`. Parent provenance/evaluation remediation: **14 passed in 8.60s**; informed-flow scenario regression **2 passed in 1.04s**. Core remediation and independent re-review remain open.

Actual pre-remediation CLI report `artifacts/mm-5c-review` created and read back **75 COMPLETED experiment records**, verified exact event dataset hashes and all recorded P&L identities. It is retained as historical evidence, not final acceptance. A new final demo must be generated after fixes and source hashes settle.

## 5C resumed candidate — gate run, review still pending

- `python -m pytest -q --tb=short`: **668 passed in 69.72s**.
- `ruff check src tests scripts`: passed; `ruff format --check`: **133 files** passed.
- `scripts/scan_current.py`: **133 files**, no findings.
- CLI `market-making-demo --output artifacts/mm-5c-candidate --steps 60 --seed 42`: completed; **75 experiments** individually read back, source/dataset byte hashes matched, all final curve/NAV identities and P&L residuals verified. HTML has five charts; persisted evaluations contain five hedge fills.
- Wheel built: **105749 bytes**, SHA-256 `1024f441c74a5529cf60211c5933502e7311d123e11ebd3785f869155c734f78`. Imported and exercised directly from wheel zip path: synthetic=True, five fills, zero residual.
- Earlier unresolved financial defects have regression-backed repairs; final independent bounded re-review is pending. These passing commands do not independently grant acceptance.

## 5C final acceptance evidence

Final bounded independent re-review **PASS**: 16 requested regressions and 46 expanded regressions independently passed; no outstanding scoped logic/security blocker. Parent post-review complete gate: **668 passed in 71.01s**, Ruff check/format passed (133 files), static scan 133 files with no findings. Exact candidate experiment/dataset/source/curve evidence and wheel execution are recorded in `docs/REVIEW_5C_FINAL.md`. Parent accepts the documented bounded long-only synthetic baseline, not production or calibrated exchange execution. Earlier FAIL verdicts and pending statuses above remain chronological history.

## 5D-A accepted mathematical/data foundation

Actual baseline 668 passed in 75.72s. Contract/provider boundary independent re-review PASS: 17 tests and 19 extra probes after exact-Decimal identity and UTC/DST repairs. BSM mathematical re-review PASS: 117 pricing/carry/CLI tests in 3.05s plus 96 independent exact-float/high-precision/parity/quadrature checks, after reproducing and repairing adjacent-rate carry cancellation. Parent post-fix full gate: **802 passed in 82.62s**, Ruff lint/format clean (**147 files**), static scan **147 files, no findings**. Runnable `options-price` CALL benchmark returned **10.450583572185572**. See `docs/REVIEW_5DA_BOUNDARY.md`, `docs/REVIEW_5DA_PRICING.md`. This accepts 5D-A only under binary64/model limitations; no full 5D acceptance. 5D-B is in progress.

## 5D Options and Volatility Platform Verification

- **5D-A:** 17 contract/boundary tests, 117 BSM pricing/carry/CLI tests, independent boundary PASS (19 probes), independent BSM PASS (96 numerical checks), full gate 802 passed.
- **5D-B:** 114 CRR/IV tests, 141 Greeks/diagnostics tests, independent mathematical review PASS, Greek underflow regression PASS, full gate 1,068 passed.
- **5D-C:** 80 historical volatility tests, 29 surface tests, 45 regime tests, independent reviews for historical vol (78 checks), surface (27 probes), and regimes (6,339 assertions) PASS, full gate 1,222 passed.
- **5D-D:** 51 ledger tests, 41 European cash settlement tests, 43 hedging tests, 5 financial/causality audit tests, independent ledger and settlement reviews PASS, full gate 1,362 passed.
- **5D-E:** 2 attribution tests, 2 features/labels tests, 1 demo integration test, 1 CLI options-demo test. Full suite: **1,368 passed in 85.72s**, Ruff check clean, Ruff format clean (**182 files**), static security scan **182 files, 0 findings**.
- Demo verified: `python scripts/demo_options.py` and `quantum options-demo --output artifacts/options-demo --seed 42` executed, generating `options_demo_summary.json`. All outputs explicitly tagged `SYNTHETIC_SIMULATION` / `MATHEMATICAL_MODEL`; live execution is `UNAVAILABLE`.

## 5E Machine Learning Research Platform Verification

- **5E-A Data & Feature Infrastructure:** 3 dataset tests (`test_ml_datasets.py`), 3 label tests (`test_ml_labels.py`), 2 feature builder tests (`test_ml_features.py`), 2 split/purging tests (`test_ml_splits.py`).
- **5E-B Baseline ML Models:** 3 model/pipeline tests (`test_ml_models.py`) verifying Naive baselines, Ridge, Random Forest, Logistic Regression.
- **5E-C Advanced Validation & Safeguards:** 3 validation tests (`test_ml_validation.py`) verifying Benjamini-Hochberg FDR control, Deflated Sharpe Ratio, and walk-forward cross validation.
- **5E-D Diagnostics & Selection:** 3 diagnostics tests (`test_ml_diagnostics.py`) verifying fold-safe feature selection, regime classification, and KS distribution drift detection.
- **5E-E Strategy Integration & Demo:** 2 strategy/registry tests (`test_ml_strategy_and_registry.py`), 1 demo integration test (`test_ml_demo.py`), 1 CLI test (`test_cli_ml_demo.py`).
- Total 5E ML test suite: **23 passed in 5.85s**.
- Full test suite: **1,391 passed in 91.97s**, Ruff check clean, Ruff format clean (**210 files**), static security scan **210 files, 0 findings**.
- Demo verified: `python scripts/demo_ml.py` and `quantum ml-demo --output artifacts/ml-demo --seed 42` executed, generating `ml_demo_summary.json` with negative control pure noise benchmark. All outputs explicitly tagged `SYNTHETIC_ML_DEMONSTRATION`; live execution is `UNAVAILABLE`.

## Phase 6 Paper Trading Infrastructure Verification

- **Feed Models & Quality Monitoring:** 4 feed/monitor tests (`test_paper_feed.py`), 2 connector tests (`test_paper_connectors.py`), 3 authorized real-feed tests (`test_paper_real_feed.py`).
- **Paper Broker Execution & Limits:** 4 broker tests (`test_paper_broker.py`) verifying order submission, crossing execution against quotes, cash limits, and partial fills.
- **Independent Reconciliation & Risk:** 2 reconciliation tests (`test_paper_reconciliation_and_risk.py`) verifying clean order/cash/position conservation and corruption detection.
- **Engine, Recording, & Replay:** 2 engine/recorder tests (`test_paper_engine_and_recorder.py`).
- **Independent Audit Regressions:** 6 regression tests (`test_paper_review_audit_fixes.py`) reproducing and resolving all 6 independent audit findings.
- **Demonstration & CLI:** 1 demo integration test (`test_paper_demo.py`), 1 CLI test (`test_cli_paper_demo.py`).
- Total Phase 6 test suite: **25 passed in 2.29s**.
- Full test suite: **1,416 passed in 93.48s**, Ruff check clean, Ruff format clean (**237 files**), static security scan **237 files, 0 findings**.
- Demo verified: `python scripts/demo_paper_trading.py` and `quantum paper-demo --output artifacts/paper-demo --steps 40 --seed 42` executed, generating `paper_demo_summary.json` and `paper_events.jsonl` with 0 reconciliation discrepancies. All outputs explicitly tagged `REAL_FEED_PAPER_TRADING`; live execution is `UNAVAILABLE`. See `docs/REVIEW_6_AUDIT.md`.

## Phase 7 Institutional Dashboard & Research Terminal Verification

- **Backend API Foundation & Security:** 3 foundation tests (`test_api_foundation.py`) verifying health checks, cryptographic session token login/me, and strict rejection of `/live` endpoints with HTTP 403 `LIVE_TRADING_DISABLED`.
- **Integrated Route Groups & SPA Serving:** 2 integration tests (`test_dashboard_routes.py`) verifying all 14 API route groups and static single-page application serving at `/`.
- **Frontend Vitest Component Tests:** 2 tests passed (`npm test` in `dashboard/`) verifying persistent navigation, paper boundary badge, kill-switch modal, and 14 page routing tabs.
- **Frontend Production Build:** Built in 3.31s with Vite + TypeScript (`dist/index.html` + asset bundle).
- **Full Backend Test Suite:** **1,421 passed in 96.58s**, Ruff lint clean, Ruff format clean (**258 files**), static security scan **258 files, 0 findings**.
- **CLI Startup Command:** Verified `quantum dashboard --host 127.0.0.1 --port 8000` via Uvicorn.
- **Documentation:** Created `docs/MILESTONE_7.md`, `docs/DASHBOARD_API.md`, `docs/DASHBOARD_SECURITY.md`.

## Phase 8 Production Readiness, Security, Reliability & Business Audit Verification

- **Phase 8A Adversarial Security Audit:** 5 safety tests (`test_security_audit_phase8.py`) verifying live endpoint structural absence, `/live` middleware block (HTTP 403), path traversal sanitization, and secret redaction (`[REDACTED]`).
- **Phase 8B Reliability & Failure Engineering:** 3 regression tests (`test_reliability_phase8.py`) verifying crossed book matching rejection, JSONL tape crash recovery via `ReplayFeedConnector.from_file`, and permanent kill-switch order blocking.
- **Phase 8D Clock Quality & Feed Invariants:** 2 timing tests (`test_feed_clock_quality_phase8.py`) verifying non-negative latency enforcement under simulated clock skew and sequence gap degradation.
- **Phase 8H Dashboard End-to-End QA:** 4 frontend tests passed in 14.42s (`npm test` in `dashboard/`) covering all 14 pages and emergency kill-switch interaction (`DashboardE2E.test.tsx`).
- **Production Build:** Rebuilt in 3.60s (`dist/index.html` + asset bundle).
- **Full Repository Suite:** **1,431 passed in 96.27s**, Ruff lint clean, Ruff format clean (**261 files**), static security scan **261 files, 0 findings** (`scripts/scan_current.py`).
- **Documentation:** Created `docs/PHASE_8_FINAL_REPORT.md`, `docs/SECURITY_AUDIT_8.md`, `docs/RELIABILITY_AUDIT_8.md`, `docs/STRATEGY_VALIDATION_8.md`, `docs/COMPLIANCE_GAP_ANALYSIS_8.md`, `docs/BUSINESS_READINESS_8.md`, `docs/OPERATIONS_RUNBOOK.md`, `docs/DISASTER_RECOVERY.md`, `docs/INCIDENT_RESPONSE.md`.

## Post-Phase 8 Empirical Validation & Business Launch Readiness Verification

- **Workstream 1 Baseline Freeze:** Release checkpoint created (`artifacts/checkpoints/v1.0.0-phase8-release.json`).
- **Workstream 2 Timestamp & Clock Quality Correction:** Removed synthetic timestamp clamping; preserved authentic raw `received_ts`, `monotonic_ts`, and `clock_offset_ms` in `MarketEvent` and `KiteMarketDataConnector`. `FeedQualityMonitor` automatically detects negative latency anomalies and degrades feed status.
- **Workstream 3 & 4 Prospective Paper Campaign Governance:** 2 unit tests (`test_paper_campaign_manager.py`) verifying immutable campaign manifest registration with SHA-256 configuration hashing and chronological session tracking including zero-trade and failed sessions (`src/quantum/paper/campaign.py`).
- **Workstream 5 & 6 Strategy Robustness Diagnostics:** 2 unit tests (`test_strategy_robustness.py`) verifying Lo (2002) asymptotic Sharpe confidence intervals, drawdown limit enforcement against internal 5.0% ceiling, and multiple testing safeguards (`src/quantum/analytics/robustness.py`).
- **Final Master Assessment:** Comprehensive empirical assessment answering all 6 core business and quantitative edge questions in `docs/EMPIRICAL_VALIDATION_REPORT.md`.
- **Full Test Suite:** **1,435 passed in 65.38s**, 4 frontend tests pass in 12.90s, Ruff check clean, Ruff format clean (**265 files**), static security scan **265 files, 0 findings**.

## Unverified deployment checks

`docker info` failed: named pipe `dockerDesktopLinuxEngine` not found. Docker image build/container execution have not succeeded and are not claimed. GitHub CI YAML exists but no remote CI run has occurred.

Final full-suite results, coverage and milestone acceptance will replace the in-progress status only after real execution.
