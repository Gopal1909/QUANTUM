# QUANTUM architecture

## Design decision: modular monolith, offline first

A single Python package uses explicit interfaces and immutable validated domain records. No broker credentials, funds, or real orders are supported. The first working path is deterministic synthetic bars -> validation -> immutable Parquet dataset -> DuckDB catalogue -> causal research -> simulation -> auditable report.

- **Data plane:** provider protocol; CSV/Parquet adapters; explicit timezone interpretation; exchange-session calendar supplied with provenance; quality reports (never silent repair); content-addressed versions, separate event time and knowledge time, source/license metadata.
- **Research plane:** NumPy/Pandas/SciPy/Statsmodels; causal features; incremental strategy SDK; local SQLite experiment catalogue (MLflow can be added later). SQLite is sufficient for one process; PostgreSQL is deferred until multi-user services justify it.
- **Simulation plane:** event-driven chronological engine; next-event execution only; configurable synthetic cost schedules; simulated orders/fills; cash/position accounting; independent risk checks before order acceptance and execution.
- **Safety plane:** live mode rejected at construction; no operational live adapter; no config/environment flag that enables live trading. A Python research process is not a security sandbox for hostile strategy code.
- **Presentation plane (Phase 7 accepted):** FastAPI backend (`src/quantum/api/`) and React/TypeScript/Tailwind SPA (`dashboard/`); 14 interactive pages; WebSockets for live ticks; localhost-only binding; live blocker middleware.

## Data conventions

Bar timestamps denote **end of interval**; price/volume describe an already completed interval. `available_at` is knowledge time and must be no earlier than the bar timestamp. Strategy inputs must satisfy both event-time and knowledge-time cutoffs. Identifiers use exchange plus symbol, not symbol alone. Asia/Kolkata is the market timezone; UTC-aware instants are permitted on storage boundaries. No naive timestamp is silently interpreted. No OHLCV forward-filling.

Corporate-action transforms must preserve raw data, use the effective date and announcement knowledge time, and label the resulting price basis. Split-adjusted prices are research prices, not historical tradable cash prices. Point-in-time index membership and verified exchange calendars must be supplied; a modern NIFTY constituent list is not a historical universe.

## Boundaries

Strategies emit intentions, never send broker orders. The execution controller owns risk enforcement and accounting. Historical bar simulations cannot estimate actual queue priority, intrabar path, exchange latency or market-making profitability. Cost examples are synthetic and must not be presented as current Indian tax rates.

## Market-making research extension (5C, bounded baseline accepted)

`strategies/market_making` separates received-data decisions from exchange-event matching through a stable timestamp/priority heap. It reuses the aggregated book, microprice/OFI, Decimal account, mandatory risk/reservations and experiment tracker. Quotes never access a broker. Only explicit synthetic event tapes are accepted. Held inventory funds maker asks; same-instrument hedging does not imply short financing. Event-manifest storage remains separate from the OHLCV registry. See `docs/MILESTONE_5C.md`.

## Options research extension (5D-A accepted, 5D-B in progress)

`research/options` isolates mathematical prices from observations. Contract prices/premiums use Decimal boundaries, numerical pricing uses validated floats, and observations carry existing Provenance with explicit synthetic status and separate exchange/receive times. Local option adapters reuse the existing local-path safety gate but never pretend a contract chain is an OHLCV DataBatch. A later separate research derivatives ledger is planned, not an extension of cash-equity shorting permissions.

## Milestone gates

Each phase requires passing targeted tests, the complete offline suite, a runnable CLI example, documented limitations and actual test output. No empty directory or interface counts as a completed subsystem. See ROADMAP.md for exact status and TEST_REPORT.md for executed evidence.
