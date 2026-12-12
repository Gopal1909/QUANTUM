# Research log

## Foundation

No trading hypothesis has been tested for profitability. The first datasets are generated from a seeded synthetic process, carry explicit provenance and licensing notes, and cannot establish market edge. Demo calendars exclude weekends only; official NSE holidays and historical index membership are not supplied.

Experiments must record strategy name, exact code revision/dirty status, dataset content version, parameters, event period, seed, costs, results, validation and notes, including unsuccessful outcomes. Chronological evaluation is mandatory; no ordinary random train/test shuffle. A synthetic result must never be relabelled historical, out-of-sample or paper.

## Verified synthetic demonstration (not trading evidence)

The resumed session ran signals-only CLI analysis on 60 generated rows, recorded 50 signals, and read back the exact SQLite experiment. A separate coarse completed-close replay produced 33 simulated fills and 34 simulated order records. Its hypothetical net P&L was negative after the fictional example fees; this is a software exercise, not evidence of edge or actual money lost/earned. Full raw output is `artifacts/phase3-demo-report.json`, persisted run `4e472d6d72f64a06b95fcd0feeb6febb`. Three disjoint synthetic fixed-parameter holdouts were exercised. No parameters were selected to improve this result.

Notebook code cells were extracted from `notebooks/01_synthetic_research.ipynb` and actually executed with the project interpreter: 160 synthetic rows, 140 signals, dataset `v1_f8997b1ff8b5119bd5378f7283328bfbff04172cb4bcf1e1e31e5e24725104a6`. Interactive Jupyter UI/kernel execution is not claimed.

## Milestone 5A: Statistical Arbitrage Research (Synthetic Simulation)

- Implemented point-in-time cointegrated pair discovery with rolling correlation, Engle-Granger ADF test on residuals, and parameter stability scoring across historical sub-windows.
- Implemented multi-method hedge ratio estimation (OLS, log-OLS, TLS) and Ornstein-Uhlenbeck continuous-time half-life parameterization.
- Verified causal long-only relative-value rotation in event-driven backtesting (`BasicPairsTradingStrategy`, `CointegrationPairsStrategy`) with synthetic transaction cost schedule.
- Built theoretical long-short pair research simulator (`ResearchPairsSimulator`) modeling short-side borrow fees (300 bps annualized) and turnover costs (10 bps). Verified that borrow fees and transaction costs represent significant drags on statistical arbitrage returns.
- Executed chronological walk-forward pair selection across disjoint holdouts with causal training-window pair selection (`scripts/demo_stat_arb.py`). Results are explicitly flagged `SYNTHETIC_SIMULATION` and do not constitute trading edge.

## Milestone 5B: Market Microstructure Research (Synthetic Simulation)

- Implemented deterministic event-driven Level 2 Limit Order Book (LOB) reconstruction with invariant sorting, crossed/locked book detection, and sequence gap recovery.
- Implemented high-frequency quote and depth features: Stoikov microprice, normalized book imbalance, Cont-Kukanov-Stoikov Order Flow Imbalance (OFI), and Trade Flow Imbalance with Lee-Ready aggressor classification.
- Implemented high-frequency realized volatility with session-aware annualization and bid-ask bounce noise diagnostics.
- Implemented institutional price impact decomposition into temporary and permanent components, plus Kyle's Lambda empirical regression.
- Implemented multi-horizon trade markout analytics (100ms, 1s, 5s) and execution quality spread decomposition ($\text{Effective Spread} \equiv \text{Realized Spread} + \text{Price Impact}$).
- Executed standalone demonstration (`scripts/demo_microstructure.py`) with 150 synthetic events, 42 executed trades, and complete feature attribution. Labeled explicitly `SYNTHETIC_MICROSTRUCTURE_RESEARCH`.

## Milestone 5C — implementation under review

Synthetic scenario research now compares predeclared market-making policies with identical inputs and configurable queue/cost/delay assumptions. No calibrated fill probabilities or real profitability have been established. Separate scenario seeds are held out without selecting a highest-P&L winner. Final artifact IDs and verified test results will be recorded after independent review.

## 5C resumed candidate evidence

`artifacts/mm-5c-candidate` contains 75 completed read-back-verified synthetic experiments, exact event byte hashes and current source hash. All persisted final curve/NAV and P&L identities match; five hedge fills occurred across the evaluation grid. Fixed/inventory/OFI are compared without winner selection. The full suite passed 668 tests; Final bounded independent re-review subsequently passed (16 requested/46 expanded regressions), and the parent post-review suite passed 668 tests in 71.01s with clean quality gates. 5C is accepted as a bounded synthetic research baseline, not market-edge validation. No simulated result establishes a real trading edge.

## 5D initial audit and foundation

Actual pre-change full suite 668 passed in 75.72s; lint/format clean and 133-file static scan without findings. No existing options module. Contract/provenance/local import/PIT regressions passed eight tests after observed RED failures; BSM pricing references and independent boundary review are underway. No options profitability experiment or full 5D acceptance exists.

## 5D-A acceptance and transition

Boundary and numerical reviews passed after regression-backed repairs; parent full A gate 802 tests passed. Exact-float carry and UTC/DST knowledge-time handling are part of the numerical/data contract. BSM reference CALL price 10.450583572185572 is a mathematical benchmark, not market data or trading returns. A point-in-time valuation bridge explicitly distinguishes observed quote, supplied unverified IV and theoretical BSM price; American contracts and missing IV without explicit model assumption are refused. CRR/IV/Greeks work has started; full 5D remains incomplete.

## 5D Options and Volatility Research Completed

All five Milestone 5D research components have been completed and verified:
1. Standardized options contracts, point-in-time quotes, and exact-identity CSV/Parquet dataset providers.
2. High-precision European BSM pricing, bounds, and intrinsic/time breakdown; CRR binomial pricing with European and American exercise backward induction; bracketed Brent IV solving; analytical and finite-difference Greeks with unit accounting.
3. Historical volatility estimators (Close, Parkinson, Garman-Klass, Rogers-Satchell), causal trailing-quantile volatility regimes, and total-variance implied volatility surface interpolation with intersected support.
4. Separate synthetic funded-long derivative research ledger, European cash settlement at exact expiry, and causal delayed delta-hedging simulation with two-clock event/receive ordering, risk loss halts, and complete NAV/basis reconciliation.
5. Taylor-series Greek P&L attribution, portfolio multi-scenario stress testing, causal chain feature extraction, forward volatility target labels, and reproducible demonstration pipeline.
Full test suite: 1,368 passed in 85.72s; static security scan: 182 files, 0 findings. All outputs are synthetic research models; live execution remains structurally UNAVAILABLE.

## 5E Machine Learning for Quantitative Trading Completed

Phase 5E implements institutional quantitative machine learning research infrastructure:
1. `MLDataset` container with explicit point-in-time `available_at` timestamps, causality invariants, and deterministic SHA-256 content hashes.
2. Causal feature engineering across returns, range-based Parkinson volatility, volume momentum, and trend strength, with strict future-perturbation invariance.
3. Forward-looking target engineering: forward returns over multiple horizons, binary/ternary direction, and forward realized volatility, with explicit target label metadata and boundary masking.
4. Chronological validation splitters (`TimeSeriesSplitter`) and `PurgedKFold` with forward label purging and post-test embargoing to eliminate target overlap and autocorrelation leakage.
5. Statistical baselines (Zero-return, Historical Mean, Majority Class), regularized linear models (Ridge, Lasso, ElasticNet, Logistic Regression), and tree ensembles (Random Forest, Gradient Boosting, HistGradientBoosting).
6. Fold-safe `MLPipeline` ensuring feature scaling is strictly fitted on training data only.
7. Multiple-testing safeguards: Benjamini-Hochberg False Discovery Rate (FDR) and Bailey & Lopez de Prado Deflated Sharpe Ratio (DSR).
8. Fold-safe feature selection and Kolmogorov-Smirnov feature distribution drift monitoring.
9. Versioned `ModelRegistry` with SHA-256 artifact verification and path traversal guards.
10. `MLPredictionStrategy` connecting ML forecasts to the Strategy SDK and mandatory RiskGate, enforcing long-only cash-equity boundaries.
11. End-to-end demo pipeline `scripts/demo_ml.py` and CLI command `quantum ml-demo` with negative control pure noise benchmark.
Full test suite: **1,391 passed in 91.97s**; static security scan: **210 files, 0 findings**. All calculations are synthetic research models; live execution remains structurally UNAVAILABLE.

## Phase 6 Real-Market-Data Paper Trading Infrastructure Completed

Phase 6 connects the research platform to incoming market data streams and local execution simulation:
1. Provider-independent market data contracts (`QuoteEvent`, `TradeEvent`, `BarEvent`) enforcing timestamp causality (`received_ts >= event_ts`).
2. `FeedQualityMonitor` detecting channel-level sequence gaps, out-of-order deliveries, crossed books, and feed silence exceeding `max_stale_seconds`.
3. Historical event replay connector (`ReplayFeedConnector`) and deterministic mock streaming provider (`MockStreamingProvider`).
4. Event-driven local `PaperBroker` executing market, limit, and stop orders with latency, slippage, and depth participation caps, while enforcing funded long-only cash constraints.
5. Independent reconciliation engine (`PaperReconciliationEngine`) auditing order lifecycle, cash, positions, fees, and NAV identity $\text{NAV} - \text{initial} \equiv \text{realized} + \text{unrealized} - \text{fees}$.
6. Market event audit recorder (`MarketEventRecorder`) writing append-only JSONL event streams with SHA-256 integrity hashes.
7. Paper trading orchestrator (`PaperTradingEngine`) integrating feed monitoring, pre-trade `RiskGate` checks, broker matching, and reconciliation.
8. Indian algorithmic trading regulatory and compliance research in `docs/PHASE6_COMPLIANCE.md`.
9. Demonstration script `scripts/demo_paper_trading.py` and CLI `quantum paper-demo`.
Full test suite: **1,407 passed in 93.42s**; static security scan: **217 files, 0 findings**. All executions occur in the local paper broker; live execution remains structurally UNAVAILABLE.

## Open research prerequisites

- Licensed, audited point-in-time NSE data and historical universe membership.
- Corporate-action announcement/effective-time history.
- Verified exchange calendars/session changes and instrument tick/lot metadata.
- Dated and professionally reviewed costs, financing and liquidity assumptions.
- Pre-registered hypothesis and validation protocol, simple baselines and multiple-testing controls.
