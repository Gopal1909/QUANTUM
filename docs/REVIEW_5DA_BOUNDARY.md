# 5D-A boundary review — failed first verdict, remediation pending approval

Independent read-only review reproduced two high-severity defects despite 130 existing/focused tests passing:

1. `Decimal.normalize()` in content identity rounds under ambient context. Different exact spots could share a version; at precision 2 even 100 and 101 collided. Parent wrote failing regression, replaced normalization with exact Decimal formatting and lexical trailing-zero canonicalization. Regression now passes, including unchanged identity across decimal contexts.
2. Direct same-ZoneInfo datetime comparisons ignored DST folds, permitting quotes 1200 seconds in the absolute future into PIT cuts and accepting already expired quotes. Parent wrote failing DST regressions; option expiry, event and receive fields now normalize to UTC after explicit precision/awareness validation. Cutoffs normalize to UTC. Future/expiry/age/distinct duplicate keys/chronology regressions pass.

A nonblocking nullable-integer import discrepancy was also reproduced: CSV `10.0` strings failed although equivalent Parquet loaded integral values. Integer domain validation remains strict; conversion now uses exact Decimal before int. CSV/Parquet nullable roundtrip regression passes.

Actual combined identity/DST/nullable command: **4 passed in 1.29s**. Scoped Ruff passed and formatting applied. No prior core cash-equity code changed. Independent bounded re-review returned **PASS**: **17 tests passed in 1.70s**, plus **19 independent executable checks** covering exact Decimal identities, low-precision contexts, UTC DST folds, expiry/freshness, chronological keys and nullable CSV/Parquet roundtrips. No outstanding scoped logic or security concern. BSM numerical implementation and pricing review remain pending. **5D-A not accepted.**

Provenance retrieval-time metadata retains the existing platform's validation conventions; event/receive/expiry enforce explicit aware microsecond precision. No real licensed option data has been supplied. Missing IV remains explicit MISSING, not zero or a fabricated numerical solution.
