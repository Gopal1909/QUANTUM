# QUANTUM roadmap and acceptance gates

Status is deliberately conservative. An interface, empty folder or passing small test does not complete the product vision.

| Phase | Status | Gate |
|---|---|---|
| 1 Foundation | BASELINE VERIFIED | Offline synthetic -> validation -> versioned Parquet/DuckDB -> CLI; local-only adapters, exact int64 volumes, strict OHLC bounds, microsecond action gating (111 review regressions, 204 data tests) |
| 2 Research | BASELINE VERIFIED | Causal statistics/features, strategy lifecycle, 2 long-only baselines, SQLite experiments, atomic signal-batch execution (independently approved in re-review) |
| 3 Backtesting | BASELINE VERIFIED | Event-driven completed-close simulator, partial fills, market/limit/stop, Decimal costs/accounting, performance analytics, disjoint holdouts (26 controller regressions) |
| 4 Portfolio/risk | BASELINE VERIFIED | 3 allocation methods (equal weight, inverse vol, min variance), mandatory pre-trade checks, post-fee projected NAV exposure, sell fee funding, sticky kill switch |
| 5 Advanced research | BASELINES VERIFIED (5A–5E) | 5A Stat Arb, 5B Microstructure, 5C Market Making, 5D Options/Volatility, 5E Machine Learning Research all completed and verified (1,391 full tests, static scan clean). Phase 6 Paper Trading is next |
| 6 Paper trading | BASELINE VERIFIED | Feed connectors (Replay, Mock, Kite live), quality monitor, local PaperBroker, crossing execution, RiskGate integration, reconciliation engine, event recorder, CLI demo; 1,416 tests pass, independent audit clean. Live execution unavailable |
| 7 Dashboard | BASELINE VERIFIED | FastAPI backend (14 route groups), WebSocket live quotes, React/TS/Tailwind SPA with 14 institutional terminal pages, strict live blocker middleware, single-command launch via `quantum dashboard` (1,421 tests pass, static scan clean). Live execution unavailable |
| 8 Readiness assessment | BASELINE VERIFIED | Comprehensive security audit, fault injection & reliability, strategy economics, SEBI/NSE regulatory gap matrix, business plan, runbooks, E2E QA, final go/no-go report (1,431 tests pass, 4 frontend tests pass, static scan clean). Live execution unavailable |

## Non-negotiable operating limits

- Live execution is unavailable and cannot be activated by changing configuration.
- No strategy is claimed profitable or deployable without independent evidence.
- Synthetic data, synthetic costs and weekday calendars never masquerade as exchange data/rates/calendars.
- Verified licensed data, point-in-time constituent membership, official calendars and a reviewed dated cost schedule are prerequisites for credible historical research.
- Future service/API authentication, permissions, resilient journalling, recovery and broker certification are separate gates.
