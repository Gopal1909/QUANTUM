# Phase 4 — Portfolio and mandatory simulation risk

**Status: baseline controller and allocation verified (26 controller regressions + 15 allocation/risk tests pass).**

## Implemented / files

- `portfolio/allocation.py`: equal weight, capped inverse volatility, constrained long-only minimum variance, configurable concentration/gross budget and unallocated cash. No automatic deployment. Inverse volatility is not labelled risk parity.
- `risk/engine.py`: strict immutable limits; order quantity/notional, cash, long-only holdings, gross/net and concentration limits, restrictions, duplicates, price deviation, missing/future/stale marks; pending-order resource reservations. Unfilled sells cannot fund buys or net down conservative exposure.
- Global/strategy stops, data/connection failure suspension at controller boundaries, prior-close daily-loss and peak drawdown circuits, sticky manual reset with explicit approval identity. The in-process gate's manual approval string is not authentication or a UI permission system.
- `backtesting/engine.py` enforces checks at acceptance and before every execution, includes outstanding orders, re-observes NAV after costs/fills, cancels pending tickets when stopped and handles simulated disconnects. Strategies receive no risk or account authority.

## Actual tests

- Risk RED: 8 missing-module failures -> GREEN 8 passed.
- Prior-close daily-loss RED: failed to halt on a new-day loss -> minimal fix stores previous marked equity -> GREEN **9 risk tests passed**.
- Allocation RED: 7 missing-module failures -> GREEN combined allocation/risk **15 passed** before the ninth risk regression.
- Controller integration is included in the **14 passing engine/runner tests** and project run **295 passed** recorded in MILESTONE_3.md.

## Scope / limitations

One trusted local strategy per engine instance; untrusted Python is not sandboxed. Long-only fully funded equity simulation only; gross and net coincide. No derivatives margin, volatility/correlation-factor exposure, sector/beta/factor constraints, full risk parity, maximum diversification, multi-strategy capital allocator, order-rate exchange RMS, real broker reconciliation or authenticated permissions. Low-level constructors are programming interfaces, not a production security boundary.

Allocation must use only training-period observations chosen by the caller. The optimization routine does not itself verify dataset knowledge time or sector metadata. The research runner does not automatically allocate capital to a strategy merely because a metric looks attractive. Kill switches stop future orders, not promise liquidation at observed prices.

**Next recommended milestone:** close review findings and numerical/controller acceptance gaps before advanced research, paper connectors or a dashboard.
