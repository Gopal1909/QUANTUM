# Controller, risk and simulation review fixes

## Overview

Independent review identified six baseline correctness issues across risk checks, order execution and performance attribution. All were reproduced with dedicated regressions in `tests/regression/test_controller_review_regressions.py` and resolved.

## Implemented fixes

1. **Post-fee exposure calculation** (`src/quantum/risk/engine.py`):
   - Pre-trade and execution exposure checks now calculate `projected_nav = equity - fees - execution_friction - pending_nav_cost`.
   - Concentration (`max_position_weight`), gross exposure (`max_gross_exposure`), and net exposure (`max_net_exposure`) are evaluated against `projected_nav`.
   - An order that would cause post-fee equity to breach exposure limits is rejected upfront without partial sizing.

2. **Sell fee funding from confirmed sale proceeds** (`src/quantum/risk/engine.py`):
   - Sells are validated against `cash + price * order.quantity >= fees`.
   - Confirmed sales can pay their own transaction charges even when available cash is zero, aligning with `Account.apply_fill`.
   - Unfilled sell proceeds continue to be quarantined and cannot fund unrelated buys.

3. **Exception-resilient order cancellation** (`src/quantum/backtesting/engine.py`):
   - `_cancel_all` terminalizes all active tickets to `CANCELLED` state before invoking strategy callbacks.
   - Callback notifications are dispatched via `_dispatch_callbacks`, ensuring all cancellations complete even if individual callback implementations raise exceptions.
   - The primary exception is preserved and subsequent callback errors are attached via standard exception notes.

4. **Consistent callback routing for duplicate orders and risk halts** (`src/quantum/backtesting/engine.py`):
   - `DUPLICATE_ORDER` rejections in `_submit` now invoke `strategy.on_order_update`.
   - Risk circuit halts triggered by post-fill equity observations (including on the final bar) invoke `_notify_risk_circuit`, which cancels pending orders and triggers `strategy.on_risk_event`.

5. **Accurate return intervals in performance annualization** (`src/quantum/analytics/performance.py`):
   - `performance_report` requires an explicit `initial_timestamp`.
   - If initial cash and the first equity observation share the same timestamp and value, no spurious zero-duration interval is created.
   - Annualized return, Sharpe, Sortino and volatility are calculated strictly over actual return intervals (`return_intervals`).

6. **Numerical stability in inverse-volatility allocation** (`src/quantum/portfolio/allocation.py`):
   - Input covariance and standard deviation calculations guard against floating-point overflow (`np.errstate`).
   - Inverse-volatility reciprocal weights are scaled by `standard.min()` to prevent overflow with extreme inputs.
   - Output weights are validated for finiteness and constraint bounds.

## Test verification

- `tests/regression/test_controller_review_regressions.py`: **26 passed in 1.38s**.
- `tests/regression/test_analytics_review_regressions.py`: **17 passed in 1.58s**.
- Scoped accounting, costs, risk gate, backtest engine, and runner integration: **138 passed in 6.02s**.
