# Milestone 5C — synthetic market-making research

**Acceptance status: ACCEPTED — bounded long-only synthetic research baseline.** No live execution, exchange calibration or profitability claim.

## Architecture and reuse

`strategies/market_making/` adds immutable Pydantic contracts, pure fair-value/quote/queue/probability functions, a single-use exchange/receive-clock controller, seeded scenario tapes, fixed-parameter evaluation and local reports. It reuses the existing `LimitOrderBook`, microprice and OFI, `Order`, Decimal `Account`, `RiskGate`/`Reservation`, markout function and SQLite `ExperimentTracker`. The completed-bar backtester is deliberately not presented as a queue engine.

The existing ledger and risk gate are long-only. Initial inventory is purchased from simulated cash at the initial mid, after risk validation; this is an explicit cost-free initialization assumption, not a historical fill. Maker asks cannot create short positions. Target inventory is a long-only research target. Hedging means delayed same-instrument inventory reduction or replenishment; cross-instrument hedges are rejected rather than fabricated.

## Mathematics

Fixed-spread is the baseline. Inventory-aware fixed spread, microprice-adjusted, OFI-adjusted and Avellaneda–Stoikov-inspired policies are available. Advanced signals are unvalidated deterministic sensitivities, not fitted predictors. Models consume received observations only.

For arithmetic Brownian price and exponential utility, exponential independent arrival intensity `lambda(delta)=A exp(-k delta)` gives the common finite-horizon approximation:

- reservation `r = S - (inventory-target) * gamma * sigma² * tau`;
- half-width `gamma * sigma² * tau / 2 + log1p(gamma/k) / gamma`;
- gamma approaching zero: half-width `1/k`.

Sigma is absolute price per square-root second, tau seconds, gamma inverse cash under a one-share convention and k inverse price distance. A controls assumed arrival count, not the approximate quote width. Target-centering, finite limits, post-only constraints and tick rounding are extensions. This is not an exact finite-inventory solution or universal optimum. Long excess inventory lowers both quotes. Bids round down and asks up to ticks; nonpositive/impossible quotes are refused. Minimum spread is enforced. See `REVIEW_5C_MATH.md` for review conventions.

## Matching and clocks

The engine validates nonempty explicitly synthetic tapes, instrument/source, aware exchange/receive times, contiguous sequence, valid initial snapshots and positive nonduplicate uncrossed depth. Exchange events update the shared book. Decisions use separately delivered depth at receive time plus feed latency. At equal timestamps external exchange messages precede our arrivals; no retroactive same-event fills.

Separate signal, decision, submission, processing, acknowledgement, cancellation, feed and hedge delay parameters are in milliseconds. Optional uniform positive jitter is seeded. Arrival rechecks market validity, costs, inventory, pending resources and post-only crossing. Quotes remain exposed until cancellation reaches the simulated exchange; a cancellation that overtakes a submitted order is rejected as not-yet-at-exchange. Explicit quote expiry releases resources without requiring another trade. No end-of-data market observations are invented.

Only eligible labelled aggressive trades advance maker queues. Touching the bid/ask does not cause a fill. UNKNOWN aggression never fills. FIFO queue-ahead is a scenario estimate from aggregated displayed depth, NOT exchange queue reconstruction: optimistic zero, baseline displayed, conservative twice displayed. Trades deplete queue-ahead before integer partial fills. A configurable fraction of trade-through volume is eligible; cancellations can reduce ahead by a configured fraction but never themselves fill. External tape remains exogenous; own simulated orders do not alter future recorded data.

Conditional mode adds an explicitly **uncalibrated** Poisson-intensity Bernoulli gate to eligible queue fills. Its probability is not a genuine exchange fill probability. Standalone reliability diagnostics support supplied prediction/outcome pairs; queue-mode report calibration is explicitly unsupported, not claimed. Scenario-generated Bernoulli observations cannot independently establish calibration.

## Risk and accounting

Every accepted and executed order uses the existing mandatory risk gate, with outstanding orders reserved. Extra inventory-limit checks do not replace it. Cash, held inventory, order limits, exposure, restrictions, freshness, deviations, daily loss and drawdown circuits remain enforced. A kill is an immediate synthetic supervisory stop, not a promise about real in-flight exchange cancellation. No autonomous reset is provided.

Money, fills, fees and attribution use Decimal. Two identities are checked to an absolute `1e-8` tolerance for Decimal averages:

`NAV - initial_cash = realized + unrealized - costs`

`NAV - initial_cash = maker_fill_to_mid_capture + holding_mid_moves + hedge_fill_to_mid_contribution - costs`

Hedge slippage is already inside hedge contribution; it is separately disclosed but not deducted twice. Adverse-selection markouts are diagnostic outcomes, not extra additive losses. Open inventory is marked at last valid depth, not forcibly liquidated. Fees are configurable fictional maker/taker bps and per-fill costs, not verified Indian taxes; rebates and borrow/margin financing are unsupported.

Maker fills record side, time, quantity, age, pre-fill reference/fair value, regime and before/after inventory. Existing passive/aggressor markout conventions are reused with explicit pre-trade mid. Missing future horizons remain missing. Forward values are used only in reports after simulation, never in quote decisions.

## Scenarios, validation and artifacts

Twelve seeded toy regimes: balanced, buyers, sellers, high volatility, low liquidity, withdrawal, jump, regime change, adverse selection, stale data, one-sided pressure, reopening. They are stress fixtures, not calibrated NSE processes. Snapshot refreshes and exogenous paths are explicit assumptions.

`compare_policies` uses identical tape/cost configuration. `walk_forward` uses snapshot-aligned chronological fixed-parameter windows, account reset, purge gap and untouched final holdout; it does not fit parameters. `stress_suite` uses predeclared queue/delay/volatility/inventory/fees/fill sensitivities and disjoint scenario seeds, with no highest-P&L selection. Synthetic held-out seeds demonstrate software robustness only, not genuine market generalization.

CLI:

```powershell
.\.venv\Scripts\python.exe -m quantum market-making-demo --output artifacts/mm-5c --steps 60 --seed 42
```

The output directory must not exist. It receives `report.json`, `report.html`, quote/fill/inventory/P&L/drawdown CSVs, exact hashed event JSONL datasets and `experiments.sqlite`. Every attempted evaluation is journaled, including failures; persisted experiments are read back by exact ID. HTML charts are static and self-contained; no dashboard dependency or network access.

## Review remediation

The first independent review returned FAIL, not approval. Repairs now separate received submission marks from exchange arrival/fill checks; reserve worst-case one-share fragmentation fees and own residual orders; add versioned feed freshness deadlines and delayed cancel races; record bootstrap, fills and final NAV separately from genuine mid observations; consume hedge depth once; and expose mark timestamp/age/usability/staleness. Walk-forward validates original provenance before slicing. Sparse markout observations beyond configurable 250ms tolerance are unavailable. Informed-flow fixtures condition future innovations, not past changes. See `REVIEW_5C_FINDINGS.md`. Final bounded independent re-review passed; see `REVIEW_5C_FINAL.md`. This does not certify the entire platform or calibrated market behavior.

## Final candidate verification and acceptance

After resuming, the outstanding risk-clock and fee-heavy-sell repairs are present. Submission/received-data risk and exchange execution risk now use separate RiskGate states; manual kill affects both. Projected sell concentration, gross/net exposure and post-cost NAV are checked. `input_validation.validate_tape` certifies the same full source contract before simulation and before walk-forward slicing, including invalid training-only depth and unused tails.

Latest complete command gate: **668 passed in 69.72s**, Ruff lint/format passed (**133 files**), static scan **133 files, no findings**. Rebuilt wheel (105749 bytes) actually executed from its own zip path: synthetic=True, five fills, zero P&L residual.

Actual candidate CLI: `market-making-demo --output artifacts/mm-5c-candidate --steps 60 --seed 42`. Read back **75 completed experiments**; source hash, exact-byte dataset hashes, final curve/NAV and P&L identities all verified. Five HTML charts and five hedge fills across persisted evaluations. Previous review/remediated folders are historical, not the current candidate. Final bounded independent re-review approved the outstanding repairs: 16 requested and 46 expanded regressions independently passed. Parent post-review complete gate: **668 passed in 71.01s**, Ruff lint/format clean, static scan 133 files with no findings. 5C is accepted within its stated synthetic research limitations. 5D has not started.

## Verification

Baseline: 485 tests passed in 64.82s, lint/format passed, static scan 104 files without findings. First parent integrated verification after CLI: 619 passed in 73.55s, lint/format passed, static scan 122 files without findings. Post-remediation parent gate: **651 passed in 73.47s**, Ruff lint/format passed (128 files), static scan 128 files without findings. Actual CLI `market-making-demo --output artifacts/mm-5c-remediated --steps 60 --seed 42` completed 75 experiments; exact records, dataset byte hashes, curve-to-final-NAV identity and P&L residuals verified. A package import probe caught missing regular-package initialization; a failing package regression preceded adding the package marker. The rebuilt wheel executed from its own zip path with synthetic=True and zero P&L residual. These earlier command results are historical; final acceptance relies on the later post-review evidence above.

## Explicit limitations

No licensed order-level data, exact exchange queues, calibrated probabilities, multi-agent endogenous matching, short financing, derivatives, actual broker, exchange certification or production permissions. Fixed configured volatility is not a fitted high-frequency estimator. Delays are scenario assumptions, not measured network distributions. Performance on large tapes has not been benchmarked. Persistent datasets are a local event-manifest extension rather than the OHLCV Parquet registry: OHLCV is never relabelled Level 2 data.
