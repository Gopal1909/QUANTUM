# 5D-D separate derivatives accounting — in progress

## Implemented first slice

`research/options/ledger.py` and `tests/unit/test_options_derivatives_ledger.py` implement synthetic, fully funded long-option accounting in isolation from the cash-equity Account/RiskGate. Decimal cash, integral contract quantities/lots, explicit multiplier/tick/currency, atomic fills, exact validated replay, weighted basis, separate gross realized/unrealized P&L and fees, immutable positions/marks/snapshots, complete fresh PIT marks and resource bounds. Arithmetic uses an isolated 96-digit half-even context; nonterminating basis allocations retain documented rounding limitations.

## Parent verification

Actual full suite: **1271 passed in 50.52s**; Ruff lint/format clean (**169 files**); static scan **169 files/no findings**. Worker reported 49 new ledger tests and 140 accounting/cost/contract tests. Independent accounting review `deleg_99de49e8` returned **FAIL** only on an overstated precision guarantee: permitted large notionals produce an identity residual of `-3e-61`, exceeding the documented absolute sub-`1e-70` assertion. Independent rational-oracle checks otherwise passed 2000 steps across 10 seeded sequences, plus funding, replay, timestamp and immutability probes. The precision contract has been corrected without accounting logic changes: 96-significant-digit, scale/history-dependent rounding; the 32-ulp tolerance applies only to the tested three-fill trace, not all histories. Parent reproduced **51 ledger tests passing**; fixed one test-format issue, then full gate **1273 passed in 51.43s**, lint/format clean, static scan169/no findings. Bounded re-review `deleg_a432d615` **PASS**: 51 tests and independent Fraction verification under low ambient precision/Inexact trapping. Parent accepts the first funded-long-option ledger slice within its explicit arithmetic limits, not all 5D-D. European cash-settlement implementation has now started; independent review and full gates will be required before accepting that extension.

## Implementation status and limitations

European cash expiry settlement is implemented in `ledger.py`, with 41 new settlement tests preserving the 51 ledger tests. It requires an explicit synthetic underlying observation at exact expiry, knowledge-time availability, unrounded intrinsic payoff, separate fees, atomic replay/collision/funding checks and no reopening. Parent full gate **1314 passed in 49.56s**, lint/format clean170files, static scan170/no findings. Independent settlement review `deleg_a2932eae` **PASS**: 92 ledger/settlement tests plus 1000 independent Fraction-oracle histories, mutated-record atomicity, DST and fee-funding probes. Parent accepts the bounded synthetic European cash-settlement slice using the prior1314-test full gate. Delayed hedge tracer implementation is now dispatched, explicitly separate from existing Account/RiskGate and with unsupported shorting/financing assumptions required to be refused or fully disclosed. Delayed hedging tracer is implemented in `hedging.py`: long European PUT plus funded long underlying only, whole-share delayed later-observation fills, received-information decisions/loss halts, explicit synthetic premiums/fills and theoretical BSM marks. CALL hedges, short borrowing, nonzero dividends and cash interest are refused/unsupported; no partial liquidity, spread/impact/taxes or end-data liquidation is assumed. Parent gate **1356 passed in 55.64s**, lint/format clean 172 files, static scan 172/no findings. Regression test `test_options_hedging_resource_limit.py` confirmed RED when unbounded stream consumed beyond 100,000 observations; GREEN achieved by bounding collection at stream consumption. Targeted suite now 135 passed (51 ledger, 41 settlement, 43 hedging/resource). Independent hedging review `deleg_29cfdeac` running. Derivative shorts/collateral, margin, financing, assignment, physical/American accounting and non-synthetic marks remain unimplemented. No assumed liquidation, observed market data, broker or live transport is claimed. These limitations prevent treating the first ledger slice as full 5D-D completion.

## Acceptance status: 5D-D ACCEPTED (Bounded Scope)

5D-D is accepted within its strictly documented synthetic research scope:
1. Funded long-option Decimal ledger with separate gross realized/unrealized P&L and fees, weighted basis, and 96-digit arithmetic (`ledger.py`).
2. European cash expiry settlement from explicit synthetic underlying observation at exact expiry with unrounded intrinsic payoffs (`ledger.py`).
3. Causal delayed delta-hedging tracer for long European PUTs hedged with funded long underlying (`hedging.py`), with two-clock event/receive ordering, risk loss halts, bounded observation ingestion, and full NAV identity reconciliation.

Independent financial reviews and regression audits:
- Ledger: 2000 rational oracle steps passed; precision contract corrected.
- Settlement: 1000 rational oracle histories passed; atomic mutation and fold rejection verified.
- Hedging: 43 unit/resource tests, 5 financial/causality audit tests (`test_options_hedging_financial_audit.py`) verifying NAV identities, hidden future perturbation invariance, loss stop halts, and rational basis reconciliation.
- Full suite: **1362 passed in 84.48s**, lint/format clean (174 files), static scan 174 files/0 findings.

Explicit limitations:
- Derivative shorts, borrow/margin, collateral models, CALL hedges requiring short underlying, physical/American assignment, cash interest, nonzero dividends, and live execution remain structurally unavailable and unimplemented.
- 5D-E is the next milestone.
