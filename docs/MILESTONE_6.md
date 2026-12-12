# QUANTUM — Phase 6
# Real-Market-Data Paper Trading Infrastructure

## Status: ACCEPTED (Local Paper Simulation Scope)

Phase 6 implements a robust, deterministic, institutional-style paper trading infrastructure. It bridges the research platform to incoming market streams while strictly preserving the non-negotiable safety invariant: **live execution is structurally unavailable**.

---

## 1. System Architecture

```
src/quantum/paper/
    ├── __init__.py
    ├── feed/
    │   ├── models.py           # QuoteEvent, TradeEvent, BarEvent, FeedStatus with causality checks
    │   ├── quality.py          # FeedQualityMonitor (sequence gaps, staleness, crossed books)
    │   ├── replay.py           # ReplayFeedConnector for historical tick/bar tapes
    │   └── mock.py             # MockStreamingProvider with deterministic prices & latency
    ├── broker/
    │   ├── orders.py           # PaperOrder (prefixed PAPER:ORD:) and PaperFill models
    │   ├── execution.py        # Crossing, slippage, execution latency, participation limits
    │   └── broker.py           # PaperBroker: position, cash, basis, and realized/unrealized P&L
    ├── reconciliation/
    │   └── engine.py           # PaperReconciliationEngine (independent order/cash/position audit)
    ├── recorder/
    │   └── recorder.py         # MarketEventRecorder (JSONL streaming audit tape with SHA-256)
    ├── engine.py               # PaperTradingEngine: orchestrates feed, broker, RiskGate, and recon
    └── demo.py                 # Reproducible paper trading demonstration
```

---

## 2. Key Components & Implementation Details

### A. Provider-Independent Market Data Feed (`feed/`)
- **Event Contracts (`models.py`):** Normalized immutable records for `QuoteEvent`, `TradeEvent`, and `BarEvent`. Enforces strict timestamp causality: `received_ts >= event_ts` (cannot receive information before exchange generation).
- **Feed Quality Monitor (`quality.py`):** Continuously tracks channel-level sequence continuity, out-of-order packet receipts, maximum feed silence thresholds (`check_staleness`), and crossed books (`bid >= ask`). Triggers strategy suspension when feed conditions degrade.
- **Replay & Mock Connectors (`replay.py`, `mock.py`):** Deterministic replay of recorded event tapes and synthetic streaming quotes with calibrated tick increments and execution latency.

### B. Event-Driven Local Paper Broker (`broker/`)
- **Isolation:** Every order generated carries an explicit `PAPER:ORD:` identifier and every fill carries `FILL:PAPER:`. No live order submission endpoints exist in the broker.
- **Order Lifecycle:** Supports `MARKET`, `LIMIT`, and `STOP` orders through `ACKNOWLEDGED`, `PARTIALLY_FILLED`, `FILLED`, `REJECTED`, and `CANCELLED` states.
- **Execution Simulation (`execution.py`):** Matches orders against incoming bid/ask quotes subject to execution latency ($T_{\text{event}} \ge T_{\text{submit}} + \text{latency}$), configurable slippage, and maximum volume participation constraints ($max\_participation$).
- **Portfolio Accounting:** Enforces long-only cash-equity boundaries. Purchases require sufficient cash and sales require existing long holdings. Calculates real-time cost basis, realized P&L, fees, and NAV.

### C. Independent Reconciliation Engine (`reconciliation/`)
- Audits paper broker state against immutable order and fill logs:
  1. **Order Conservation:** $\text{Quantity} = \text{Filled} + \text{Remaining}$.
  2. **Position Conservation:** $\text{Position}_{\text{instrument}} = \sum \text{Buy Fills} - \sum \text{Sell Fills}$.
  3. **Cash Conservation:** $\text{Cash} = \text{Initial Cash} - \sum \text{Buys} + \sum \text{Sells} - \text{Fees}$.
  4. **P&L Identity:** $\text{NAV} - \text{Initial Cash} = \text{Realized P&L} + \text{Unrealized P&L} - \text{Total Fees}$.
- Automatically flags discrepancies and halts affected strategies upon discrepancy detection.

### D. Audit Recording & Replay (`recorder/`)
- Appends all processed market events to an immutable JSONL tape.
- Computes SHA-256 stream integrity hash for reproducible post-trade forensics and replay.

### E. Orchestration & Mandatory Risk Controls (`engine.py`)
- Integrates `FeedQualityMonitor`, `RiskGate`, `PaperBroker`, `PaperReconciliationEngine`, and `MarketEventRecorder`.
- All candidate orders must pass through pre-trade risk checks (`max_order_quantity`, `max_order_notional`, post-fill cash feasibility) before submission.
- Automatically suspends order generation upon feed staleness or sequence gaps.

---

## 3. Demonstration & Reproducibility

- Script: `scripts/demo_paper_trading.py`
- CLI command: `quantum paper-demo --output artifacts/paper-demo --steps 40 --seed 42`
- Persists:
  - `artifacts/paper-demo/paper_demo_summary.json` (portfolio NAV, cash, fills, reconciliation status)
  - `artifacts/paper-demo/paper_events.jsonl` (audit event tape with SHA-256 hash)

---

## 4. Verification Evidence

- Total Phase 6 unit & integration tests: **25 passed** (including 6 independent audit regression tests in `test_paper_review_audit_fixes.py` and real feed tests in `test_paper_real_feed.py`).
- Full test suite: **1,416 passed in 93.48s**.
- Static security scan: **237 files scanned, 0 findings** (`scripts/scan_current.py`).
- Ruff checks: **All checks passed, 237 files formatted**.
- Independent audit report: `docs/REVIEW_6_AUDIT.md`.

---

## 5. Explicit Limitations & Regulatory Boundary

- All executions occur exclusively in the local in-process `PaperBroker`.
- Live exchange connectivity, live broker API endpoints, or automated real-money fund transfers are structurally **UNAVAILABLE**.
- Operating a paper trading simulation does not authorize live algorithmic execution under SEBI or NSE regulations. Formal exchange algo approvals, broker API accreditation, and compliance certifications are required prior to live deployment (see `docs/PHASE6_COMPLIANCE.md`).
