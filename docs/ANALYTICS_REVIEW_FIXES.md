# Analytics/allocation independent-review corrections

## Annualization interval defect

Reviewer reproduced an engine NAV sequence `[10000, 10000, 10010]` at three dated closes with initial valuation coinciding with the first close. Prepending an untimed initial-cash value created three returns where there are only two actual close-to-close intervals, changing annualized return, Sharpe and volatility.

`performance_report` now requires `initial_timestamp`. It validates an aware initial instant no later than the first NAV; if it is the same instant the first NAV must equal initial cash, and no duplicate baseline is added. An earlier timestamp provides a genuine additional interval. Metrics expose `return_intervals` and the initial timestamp. Zero-interval samples have undefined annualized/quantile metrics rather than an invented interval. Engine initial timestamp integration is owned by the controller corrective task.

Existing standalone test fixtures were updated to explicitly timestamp their initial baseline on the preceding day; this preserves the intended valid sample instead of silently assuming it.

## Nonfinite inverse-volatility weights

Reviewer supplied finite returns of magnitude `1e160`, which overflowed squared volatility and could produce NaN weights. Allocation now converts numerical overflow/invalid/division failures to ValueError, checks computed standard deviations, uses scaled reciprocal volatilities, checks normalization and enforces finite bounded budget-compliant final weights. Minimum-variance computed weights are also checked for finiteness.

## Actual regression evidence

- New regression run before fixes: **4 failed, 1 passed**. Failures reproduced missing interval-count handling, accepted untimed baseline, accepted same-time discontinuity, and overflow escaping as a RuntimeWarning. Existing tiny-volatility refusal was already supported.
- Corrected annualization plus existing performance suite: **6 passed, 2 deselected**.
- Combined new regressions/performance/allocation: **15 passed in 1.50s**.
- Scoped Ruff lint passed and 3 files were formatted.

## Independent corrective review

Separate reviewer approved only these bounded corrections: **15 targeted tests passed**, scoped Ruff lint/format passed, original same-time three-NAV example yields exactly **2 intervals**, extreme finite scales raise ValueError and **100** deterministic inverse-volatility constraint probes passed. Earlier-baseline and zero-interval probes also passed; parent then persisted those controls as regressions. Engine initial-timestamp integration and broader controller approval remain separate.

These corrections address the baseline defects only. Annualization still requires an explicitly appropriate observation frequency; synthetic/intraday observations do not establish annual edge. Equal-weight allocation does not require a covariance estimate, and returns cutoffs remain the caller's responsibility. Controller review fixes and the integrated suite remain separate gates.
