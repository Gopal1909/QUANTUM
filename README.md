# QUANTUM

Offline-first quantitative research and **simulation-only** infrastructure for an India-first proprietary research team. This is staged software under active implementation, not an institutional production system or a claim of trading edge.

## Quick start (Windows)

```powershell
cd D:\Hermes\quantum
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,api]"
.\.venv\Scripts\python.exe -m quantum doctor
.\.venv\Scripts\python.exe -m quantum demo --output artifacts/my-first-demo
.\.venv\Scripts\python.exe -m quantum check-config config/quantum.toml
.\.venv\Scripts\python.exe -m pytest -q
```

Use the project interpreter explicitly. The machine's unqualified `pip` and `python3` may refer to different installations. No global Python packages or Hermes settings need changing.

Linux/macOS equivalent: `python3.11 -m venv .venv`, `.venv/bin/python -m pip install -e '.[dev,api]'`, `.venv/bin/python -m pytest -q`.

## Safety and evidence

- `LIVE` mode is not representable; no operational live broker implementation exists.
- Credentials are not needed for tests or demonstrations. Never put secrets in chat or source control.
- Synthetic datasets and synthetic fee assumptions are not exchange data or current Indian transaction tax schedules.
- No profitability, real-money return, legal authorization, or production-readiness claim is made.
- See [ROADMAP](ROADMAP.md) for exact phase status, [TEST_REPORT](TEST_REPORT.md) for actual commands/results, and [RISK_POLICY](RISK_POLICY.md) for limits.

## Architecture

Modular Python monolith with `src/quantum/` business logic, explicit provider interfaces, immutable Parquet data versions and DuckDB catalogue. Research artifacts remain local under `artifacts/` and are excluded from Git. See [ARCHITECTURE](ARCHITECTURE.md).

## Offline research commands

The existing demo dataset is explicitly synthetic. From the project directory:

```powershell
.\.venv\Scripts\python.exe -m quantum datasets --store artifacts/phase1-demo/store
.\.venv\Scripts\python.exe -m quantum research --store artifacts/phase1-demo/store --version v1_3f39ef416cafc7bf78b5910e5f332141398bbbf62f31c7b1fb2f37d7c09beebb --lookback 5 --tracker artifacts/research.sqlite
.\.venv\Scripts\python.exe -m quantum backtest --store artifacts/phase1-demo/store --version v1_3f39ef416cafc7bf78b5910e5f332141398bbbf62f31c7b1fb2f37d7c09beebb --lookback 5 --tracker artifacts/backtests.sqlite
.\.venv\Scripts\python.exe -m quantum stat-arb-pairs --store artifacts/phase1-demo/store --version v1_3f39ef416cafc7bf78b5910e5f332141398bbbf62f31c7b1fb2f37d7c09beebb --lookback 60
.\.venv\Scripts\python.exe -m quantum stat-arb-walk --store artifacts/phase1-demo/store --version v1_3f39ef416cafc7bf78b5910e5f332141398bbbf62f31c7b1fb2f37d7c09beebb --train-size 40 --test-size 15
.\.venv\Scripts\python.exe scripts/demo_stat_arb.py
.\.venv\Scripts\python.exe -m quantum microstructure-demo --events 150 --seed 42
.\.venv\Scripts\python.exe scripts/demo_microstructure.py
.\.venv\Scripts\python.exe -m quantum experiments --tracker artifacts/backtests.sqlite
```

For a new dataset, `quantum synthetic --output artifacts/my-bars.csv --periods 80 --seed 42`, then `quantum ingest artifacts/my-bars.csv --provenance artifacts/my-bars.provenance.json --store artifacts/my-store`. Use the returned version exactly. Existing dataset/provenance files are not overwritten.

`research` evaluates signals, not trades/P&L. `backtest` simulates only later completed-close fills and fictional versioned fees; it refuses real data with those default fictional costs. The simulation is not exchange order-book replay or production-ready execution. See [MILESTONE_2](docs/MILESTONE_2.md), [MILESTONE_3](docs/MILESTONE_3.md), [MILESTONE_4](docs/MILESTONE_4.md), [MILESTONE_5A](docs/MILESTONE_5A.md), [MILESTONE_5B](docs/MILESTONE_5B.md) and the conservative roadmap for gaps.

`notebooks/01_synthetic_research.ipynb` supplies an interactive workflow; select the project virtualenv in your notebook tool. Jupyter is not required for CLI/tests and is not installed by the base package.

## Synthetic market-making research (5C — bounded research baseline accepted)

Run `.\.venv\Scripts\python.exe -m quantum market-making-demo --output artifacts/mm-5c --steps 60 --seed 42`. The output folder must not exist. Reports contain synthetic quote/fill histories, inventory/P&L/drawdown charts, comparisons and experiment records. This is long-only funded-inventory research, not exchange execution; see [MILESTONE_5C](docs/MILESTONE_5C.md) for assumptions and acceptance status.

## Options research (Milestone 5D completed)

The `quantum.research.options` platform provides:
- Standardized contract specifications and point-in-time observation models (`models.py`, `providers.py`).
- European BSM pricing, intrinsic/time-value breakdown, no-arbitrage bounds (`pricing.py`).
- Binomial (CRR) pricing with European and American exercise backward induction (`binomial.py`).
- Implied volatility inversion with bracketed Brent solving and convergence status (`implied_volatility.py`).
- Analytical and independent finite-difference Greeks with portfolio aggregation (`greeks.py`, `diagnostics.py`).
- Historical volatility estimators (Close, Parkinson, Garman-Klass, Rogers-Satchell) and causal regimes (`historical_volatility.py`, `regimes.py`).
- Implied volatility surface total-variance interpolation across log-forward moneyness and maturity (`surface.py`).
- Isolated synthetic funded-long derivative ledger and cash-settled European expiry (`ledger.py`).
- Causal delayed delta-hedging simulation with two-clock event/receive ordering and loss halts (`hedging.py`).
- Greek P&L Taylor-expansion attribution and multi-parameter portfolio stress testing (`attribution.py`).
- Causal options chain feature extraction and forward-looking volatility target labels (`features.py`).
- Reproducible end-to-end options demonstration via `python scripts/demo_options.py` and `quantum options-demo`.

All calculations are synthetic research models. Live execution is structurally UNAVAILABLE. See [MILESTONE_5D](docs/MILESTONE_5D.md).

## Machine learning research (Milestone 5E completed)

The `quantum.ml` subsystem provides an institutional quantitative machine-learning research platform:
- Causal point-in-time `MLDataset` with `available_at` timestamps and deterministic SHA-256 content hashing.
- Causal feature engineering (lagged returns, Parkinson volatility, volume momentum, MACD trend strength).
- Target engineering (forward returns over multiple horizons, binary/ternary direction, forward realized volatility).
- Strict chronological validation (`TimeSeriesSplitter`) and `PurgedKFold` with forward label purging and post-test embargoing.
- Naive baselines (Zero-return, Historical Mean, Majority Class) and regularized linear/tree models (Ridge, Lasso, ElasticNet, Logistic Regression, Random Forest, Gradient Boosting, HistGradientBoosting).
- Multiple-testing controls: Benjamini-Hochberg False Discovery Rate (FDR) and Bailey-Lopez de Prado Deflated Sharpe Ratio (DSR).
- Fold-safe feature selection and Kolmogorov-Smirnov distribution drift monitoring.
- Model artifact registry (`ModelRegistry`) with content hashing and path-traversal safeguards.
- Strategy SDK prediction adapter (`MLPredictionStrategy`) enforcing long-only cash-equity boundaries and mandatory RiskGate checks.
- End-to-end reproducible research demonstration via `python scripts/demo_ml.py` and `quantum ml-demo`, including a negative control pure-noise benchmark.

See [MILESTONE_5E](docs/MILESTONE_5E.md).

## Paper trading infrastructure (Phase 6 completed)

The `quantum.paper` subsystem provides an institutional-style paper trading and real-market-data execution platform:
- Provider-independent streaming feed models (`QuoteEvent`, `TradeEvent`, `BarEvent`) with timestamp causality (`received_ts >= event_ts`).
- Streaming feed quality monitor (`FeedQualityMonitor`) detecting sequence gaps, latency, staleness, and crossed books.
- Replay and mock connectors (`ReplayFeedConnector`, `MockStreamingProvider`).
- Local event-driven `PaperBroker` matching market/limit/stop orders with latency, slippage, participation limits, and funded long-only cash accounting.
- Independent reconciliation engine (`PaperReconciliationEngine`) auditing order lifecycle, positions, cash, fees, and NAV identities.
- Market event recorder (`MarketEventRecorder`) writing JSONL audit tapes with SHA-256 stream hashes.
- End-to-end demonstration runnable via `python scripts/demo_paper_trading.py` and `quantum paper-demo`.
- Indian algorithmic trading compliance and regulatory research in `docs/PHASE6_COMPLIANCE.md`.

Live execution remains structurally **UNAVAILABLE**. See [MILESTONE_6](docs/MILESTONE_6.md).

## Institutional Trading Dashboard & Research Terminal (Phase 7 completed)

The QUANTUM dashboard is an institutional-style web application and real-time research terminal:
- **FastAPI backend** (`src/quantum/api/`) serving 14 route groups, token session authentication, and WebSocket live quotes streaming (`/ws/live`).
- **React 18 + TypeScript + Tailwind SPA** (`dashboard/`) with a dark-first institutional aesthetic, persistent navigation, real-time market ribbon, and emergency kill-switch modal.
- **14 interactive terminal pages:** Overview, Market Monitor, Strategy Lab, Paper Terminal, Research Hub, Backtesting, Portfolio & Risk, Market Making, Options Analytics, ML Model Registry, Data Infrastructure, Experiment Tracker, Audit Logs, Settings.
- **Structural isolation:** Live execution is strictly unavailable; requests to `/live` are blocked with HTTP 403 `LIVE_TRADING_DISABLED`.
- **Single-command launch:**
  ```powershell
  .\.venv\Scripts\python.exe -m quantum dashboard --host 127.0.0.1 --port 8000
  ```
- See [MILESTONE_7](docs/MILESTONE_7.md), [DASHBOARD_API](docs/DASHBOARD_API.md), and [DASHBOARD_SECURITY](docs/DASHBOARD_SECURITY.md).

## Production Readiness, Security, Reliability & Business Audit (Phase 8 completed)

QUANTUM has completed its comprehensive Phase 8 independent production readiness audit:
- **Cybersecurity & Boundary Audit:** Proved structural absence of live exchange order endpoints, verified `/live` middleware block (HTTP 403 `LIVE_TRADING_DISABLED`), path traversal sanitization, and secret redaction (`[REDACTED]`). See [SECURITY_AUDIT_8](docs/SECURITY_AUDIT_8.md).
- **Reliability & Failure Engineering:** Fault injection tests for crossed books, sequence gaps, clock skew, and deterministic JSONL tape crash recovery via `ReplayFeedConnector.from_file`. See [RELIABILITY_AUDIT_8](docs/RELIABILITY_AUDIT_8.md).
- **Strategy Economic Edge & Classification:** Evaluated 5 strategy families under realistic Indian costs (STT, GST, stamp duty, turnover fees, slippage); established empirical classification (`BACKTEST_VALIDATED` / `RESEARCH_ONLY`). See [STRATEGY_VALIDATION_8](docs/STRATEGY_VALIDATION_8.md).
- **Indian Regulatory Compliance & Business Model:** SEBI Feb 4 2025 circular audit, NSE Algo registration standards, OTR penalties, proprietary trading (Model A) vs retail SaaS vs external funds, and Year 1 OPEX budget (₹16 Lakhs). See [COMPLIANCE_GAP_ANALYSIS_8](docs/COMPLIANCE_GAP_ANALYSIS_8.md) and [BUSINESS_READINESS_8](docs/BUSINESS_READINESS_8.md).
- **Operational Runbooks:** Created [OPERATIONS_RUNBOOK](docs/OPERATIONS_RUNBOOK.md), [DISASTER_RECOVERY](docs/DISASTER_RECOVERY.md), and [INCIDENT_RESPONSE](docs/INCIDENT_RESPONSE.md).
- **Final Go/No-Go Verdict:** **CONDITIONAL GO for research and proprietary paper trading; ABSOLUTE NO-GO for real-money execution.** See [PHASE_8_FINAL_REPORT](docs/PHASE_8_FINAL_REPORT.md).

## Empirical Validation & Business Launch Readiness Programme (Post-Phase 8 completed)

QUANTUM has implemented its empirical validation, clock fidelity, and campaign governance programme:
- **Baseline Freeze Checkpoint:** Release checkpoint recorded in `artifacts/checkpoints/v1.0.0-phase8-release.json`.
- **Timestamp Fidelity & Clock Quality:** Eliminated artificial timestamp clamping; authentic raw `received_ts`, `monotonic_ts`, and `clock_offset_ms` are preserved in `MarketEvent` and `KiteMarketDataConnector`. `FeedQualityMonitor` automatically detects negative latency anomalies and degrades feed status.
- **Prospective Paper Campaign Governance:** `PaperCampaignManager` (`src/quantum/paper/campaign.py`) enforces immutable campaign configurations, SHA-256 parameter hashing (`config_hash`), and chronological session ledgers capturing zero-trade and failed sessions.
- **Statistical Robustness Diagnostics:** `src/quantum/analytics/robustness.py` calculates Lo (2002) asymptotic Sharpe confidence intervals and enforces predeclared internal criteria (90 sessions, 5.0% maximum drawdown ceiling).
- **Master Empirical Assessment:** Comprehensive report answering all 6 core business and quantitative edge questions in [EMPIRICAL_VALIDATION_REPORT](docs/EMPIRICAL_VALIDATION_REPORT.md).

## Project documents

`README.md`, `ARCHITECTURE.md`, `ROADMAP.md`, `CHANGELOG.md`, `RESEARCH_LOG.md`, `RISK_POLICY.md`, `COMPLIANCE.md`, `TEST_REPORT.md` form the implementation and evidence record. Implemented capabilities are listed in the final milestone report; future plans are not working features.
