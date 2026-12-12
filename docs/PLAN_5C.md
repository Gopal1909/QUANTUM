# Milestone 5C implementation plan and continuation audit

Baseline actually rerun: 485 tests passed in 64.82s; repository Ruff lint/format clean; static scanner 104 files, no findings. Python 3.11.6 project virtualenv. Preserve staged/untracked work; no commits or repository recreation.

Reuse Account (Decimal, long-only), RiskGate/Reservation (mandatory checks at submission and fill), Order, LimitOrderBook, microprice/OFI and markout calculations, ExperimentTracker. The bar engine is not reused for matching: it explicitly cannot infer intrabar queues.

Scope: synthetic-only two-clock event-driven simulator, long-only held-inventory maker asks. No short financing or real transport. Same-instrument hedge is an inventory reduction or replenishment, not an independent offsetting derivative position. These constraints must appear in every report.

Vertical gates:
1. Immutable configuration/quote/fill models and seeded scenario tapes.
2. Independent mathematical quoting, queue depletion and uncalibrated fill assumptions.
3. Exchange/receive clock replay; pending reservations; arrival and fill risk revalidation; delayed cancel/ack; no touch fills.
4. Decimal inventory and two independent P&L identities; markouts as outcomes only.
5. Multi-policy scenario comparison, untouched synthetic holdouts, stresses, persistent experiment readback, report artifacts and CLI.
6. Adversarial review, regressions, entire previous suite and quality checks; no 5D advancement until passed.

Final status: bounded synthetic baseline ACCEPTED after regression-backed repairs, independent re-review and 668-test post-review full gate. See MILESTONE_5C.md for exact scope and limitations. Original audit follows for historical context. Passing baseline tests does not prove old financial descriptions correct. In particular 5B source defaults are not explicit synthetic flags, book sequence/receive handling is permissive, and markout fallback requires guarding in 5C. Engine uses an explicit synthetic tape wrapper and validates timestamps/sequences; markouts always supply pre-trade mid.
