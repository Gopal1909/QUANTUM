# 5C independent review — historical failed verdicts

Final disposition: blockers repaired and final bounded independent re-review PASS; parent accepted the documented synthetic baseline after 668 tests passed. See `REVIEW_5C_FINAL.md`. The failed verdicts below are preserved as history, not current unresolved findings.

**FAIL / not accepted.** Independent read-only reviewer found no scoped direct security concern but reproduced financial/engineering blockers. Passing tests did not waive them.

1. Received/exchange isolation: hedge requested prices, order references and submission risk leaked unreceived market state. Hedge requested price regression already fixed during review; full submission isolation assigned to a separate remediation worker.
2. Valuation curve: bootstrap and arrival fills missing; separate observation collection from valuation recording. Fill recording initially repaired; complete mark age/validity handling assigned.
3. Fragmentation: fixed per-fill costs can leave active partial remainders underfunded. Reserve bounded worst-case fragmentation and residual order exposure.
4. Feed outage: freshness checked only when another feed arrives. Schedule freshness deadline, cancel with ordinary delay and preserve cancellation races.
5. Sparse markouts: enforce maximum horizon observation lag. Added sparse-tape regression and configurable 250ms default guard; targeted pass.
6. Stale marks: report last valid mark timestamp, age and executable-book status rather than implying fresh NAV after invalid depth.
7. walk_forward provenance: slicing replaced synthetic=False with the child wrapper's true default and ignored training-source validation. Added two failing regressions, validated original envelope/complete source sequence and provenance, preserved child flag; 14 provenance/evaluation tests passed.

Additional adversarial findings: consume hedge depth once; refuse off-tick inputs; test UNKNOWN trade/no-touch/cancel races. Off-tick input and missing fill-valuation regressions passed after parent fixes. Existing 5B generator ADD semantics diverge from its cache, so it is NOT used as 5C evidence; 5C has its own seeded authoritative snapshot tape generator.

Informed-flow fixture now conditions the NEXT price innovation on prior aggression, not previous price movement. Deterministic forward-sign test observed RED then GREEN. Report gained cumulative fill-to-mid capture and observed-horizon adverse-selection charts, not additive accounting deductions.

Core remediation subsequently passed **23 dedicated regressions**, followed by a parent **651-test full suite**, lint/format and static scan (128 files). A rebuilt wheel was imported and exercised directly from its zip path. Final independent re-review is pending.

Second independent review reproduced three remaining blockers: hidden exchange risk-circuit disclosure, fee-heavy sell exposure, and incomplete original-depth validation in folds. Repairs now present after the pause use two risk clocks, projected sell exposure checks, and shared complete tape validation. Parent latest full gate: **668 passed in 69.72s**, lint/format/static scan clean (133 files). Bounded re-review of these exact repairs is pending.

No milestone close, production or live-execution approval. Final independent re-review and full integrated gates required after repairs settle. Earlier `artifacts/mm-5c-review` contains pre-remediation results and is retained as historical evidence, not final acceptance.
