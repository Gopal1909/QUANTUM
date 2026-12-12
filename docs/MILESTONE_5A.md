# Phase 5A — Statistical Arbitrage Research

**Status: Milestone 5A verified (18 targeted unit/integration tests pass; full suite 470 passed).**

## 1. Implemented Components & Files

- `src/quantum/strategies/stat_arb/spread.py`:
  - Mathematical spread construction: price spread $S_t = P_{A,t} - \beta P_{B,t} - \alpha$ and log-price spread.
  - Multi-method hedge ratio estimation: OLS regression, log OLS, and Total Least Squares (TLS / Orthogonal Distance Regression) with zero residual variance guards.
  - Strictly causal rolling hedge ratio calculation without future lookahead.
  - Ornstein-Uhlenbeck (OU) mean-reversion parameter estimation: AR(1) discrete mapping with analytic half-life calculation $t_{1/2} = -\ln(2) / \ln(1 + \lambda)$; strictly rejects non-mean-reverting and explosive series ($\lambda \ge 0$).
  - Degenerate input handling: rejects mismatched lengths, NaN/infinite values, zero-variance inputs, negative prices for log models, and insufficient sample sizes.

- `src/quantum/strategies/stat_arb/discovery.py`:
  - Point-in-time pair candidate discovery (`discover_pairs`): screens candidate universes using strictly causal data up to `as_of` (`timestamp <= cutoff` and `available_at <= cutoff`).
  - Cointegration testing: Engle-Granger two-step procedure via Augmented Dickey-Fuller on residuals with AIC lag selection and constant trend.
  - Diagnostic metrics: rolling correlation, rolling cointegration statistics, rolling hedge ratios, and parameter stability scoring across historical sub-windows.
  - Explicit distinction between causal discovery (`POINT_IN_TIME`) and diagnostic full-sample screening (`RESEARCH_FULL_SAMPLE_DIAGNOSTIC`), preventing inadvertent lookahead.
  - Synthetic test fixture generator (`generate_cointegrated_universe`): generates multi-instrument cointegrated processes explicitly flagged `synthetic=True`.

- `src/quantum/strategies/stat_arb/strategies.py`:
  - `BasicPairsTradingStrategy`: Long-only cash-equity relative-value rotation strategy operating strictly within the QUANTUM Strategy API. Allocates capital to underpriced asset when spread is cheap ($Z \le -entry\_z$), rotates to overpriced asset when rich ($Z \ge +entry\_z$), and exits to flat cash when mean-reverted ($|Z| \le exit\_z$).
  - `RollingHedgeRatioPairsStrategy`: Dynamically updates OLS hedge ratios causally bar-by-bar using a trailing rolling window without future lookahead.
  - `CointegrationPairsStrategy`: Periodically verifies cointegration p-value; automatically forces position state to FLAT upon cointegration breakdown (`cointegration_breakdown`).
  - `MultiPairPortfolioStrategy`: Distributes portfolio capital equally across multiple independent pair strategies, isolating signals and risk budgets.

- `src/quantum/strategies/stat_arb/research_simulator.py`:
  - Theoretical long-short research simulation (`ResearchPairsSimulator`) for pair spread evaluation.
  - Accurately models synthetic short equity positions with explicit daily borrow fee deductions (configurable annual basis points, e.g., 300 bps).
  - Explicitly accounts for turnover transaction costs on each position rebalance (e.g., 10 bps).
  - P&L attribution: partitions returns into Gross Price P&L, Borrow Fees, and Trading Costs.
  - Clearly labelled `"result_class": "RESEARCH_ONLY_LONG_SHORT_SIMULATION"` with explicit disclaimer that short positions are unsupported in live cash execution.

- `src/quantum/strategies/stat_arb/validation.py`:
  - Walk-forward cointegration selection (`walk_forward_stat_arb`): evaluates pair strategies across disjoint chronological train/test blocks with customizable purge gaps. Discovers pairs point-in-time per training block and evaluates on unseen out-of-sample data.
  - Parameter sensitivity grid (`parameter_sensitivity_stat_arb`): evaluates performance stability across entry and exit z-score thresholds.
  - Capacity and liquidity diagnostics (`capacity_and_liquidity_diagnostics`): assesses whether trading volume or rebalance notionals exceed market participation limits against average daily volume (ADV).

- `src/quantum/cli.py` & `scripts/demo_stat_arb.py`:
  - CLI subcommands `stat-arb-pairs` and `stat-arb-walk`.
  - Standalone reproducible demonstration script verifying end-to-end functionality.

## 2. Test Execution & Evidence

- Targeted unit & integration tests (18 tests, 100% pass):
  - `tests/unit/test_stat_arb_spread.py`: 5 passed.
  - `tests/unit/test_stat_arb_discovery.py`: 4 passed.
  - `tests/unit/test_stat_arb_strategies.py`: 4 passed.
  - `tests/unit/test_stat_arb_research_simulator.py`: 1 passed.
  - `tests/unit/test_stat_arb_validation.py`: 3 passed.
  - `tests/integration/test_cli_stat_arb.py`: 1 passed.
- Full repository test suite:
  - **470 passed in 60.67s** (0 regressions).
- Linting & Formatting:
  - `ruff check src tests scripts`: All checks passed.
  - `ruff format --check src tests scripts`: 86 files verified formatted.
- Security scanner:
  - `scripts/scan_current.py`: 86 files scanned, 0 findings.

## 3. Known Limitations & Operating Boundaries

1. **Cash Execution Boundary**: In-engine execution is strictly long-only fully-funded cash equity. Synthetic short exposure in pairs research is confined to `ResearchPairsSimulator` and clearly marked `RESEARCH_ONLY`.
2. **Synthetic Data**: All built-in demonstration fixtures are synthetic and cannot be interpreted as actual trading edge or market profitability.
3. **Cointegration Instability**: Financial cointegration relationships are non-stationary and subject to structural breaks. The system includes rolling diagnostics and automated gating, but cannot guarantee future parameter persistence.
4. **Live Execution**: Structurally unavailable. Operating mode `LIVE` is strictly rejected by the configuration and architecture.
