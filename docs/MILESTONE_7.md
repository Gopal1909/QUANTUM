# Milestone 7: Institutional Quantitative Trading Dashboard & Research Terminal

**Status:** **ACCEPTED**  
**Milestone:** Phase 7  
**Platform:** FastAPI Backend + React/TypeScript/Tailwind Frontend Single-Page Application (SPA)  
**Host Binding:** `127.0.0.1:8000` (Localhost-Only)

---

## 1. Executive Summary

Phase 7 provides a unified, institutional-style research and paper-trading terminal for the QUANTUM platform. The dashboard integrates seamlessly with all existing Phase 1–6 subsystems (Data Infrastructure, Research SDK, Backtesting, Risk/Portfolio, Stat Arb 5A, Microstructure 5B, Market Making 5C, Options 5D, Machine Learning 5E, and Paper Trading 6), offering real-time streaming market data, order lifecycle controls, quantitative analytics, and audit logging.

Crucially, **the strict execution boundary is preserved**:
- The dashboard operates exclusively with the local `PaperBroker`.
- Live order execution is structurally unavailable (`LIVE_TRADING_DISABLED`, HTTP 403 Forbidden).
- No broker credentials or secrets are accessible or stored in the frontend.

---

## 2. Architecture & Subsystems

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       QUANTUM REACT FRONTEND (SPA)                          │
│  (Dark-theme, JetBrains Mono/Inter, Persistent Nav, Top Market Ticker, WSS)  │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ HTTP REST & WebSockets (/ws/live)
┌──────────────────────────────────────▼──────────────────────────────────────┐
│                            FASTAPI BACKEND                                  │
│  (127.0.0.1:8000, Token Auth, CORS, Live Blocker Middleware, Lifespan WSS) │
├─────────────────────────────────────────────────────────────────────────────┤
│  • /api/v1/dashboard/overview   • /api/v1/market/watchlist & history        │
│  • /api/v1/strategies/          • /api/v1/paper/ (orders, fills, portfolio) │
│  • /api/v1/research/ (5A-5E)    • /api/v1/backtests/runs                    │
│  • /api/v1/portfolio/ & /risk/  • /api/v1/options/ & /ml/                   │
│  • /api/v1/data-health/         • /api/v1/experiments/ & /audit/            │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ Canonical State Container (AppState)
┌──────────────────────────────────────▼──────────────────────────────────────┐
│                          QUANTUM CORE ENGINES                               │
│  • PaperTradingEngine            • FeedQualityMonitor (Zero Gap Causality)  │
│  • Pre-Trade RiskGate            • ModelRegistry (Joblib / Integrity Hash)  │
│  • ExperimentTracker (SQLite)    • DatasetStore (Parquet / DuckDB)          │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. The 14 Terminal Pages

1. **Overview:** Portfolio NAV, cash, realized/unrealized P&L, strategy counts, feed health, and system status.
2. **Market Monitor:** Live watchlist, 1-minute OHLC candlestick charts, and Phase 5B microstructure metrics (OFI, Kyle's $\lambda$, microprice).
3. **Strategy Lab:** Strategy catalogue with Start / Pause / Stop controls for verified PAPER strategies.
4. **Paper Trading Terminal:** Full order lifecycle tracking (`PAPER:ORD:`), fill history (`FILL:PAPER:`), fees breakdown, and manual order ticket.
5. **Research Hub:** Unified interface for Statistical Arbitrage (5A), Microstructure (5B), Options (5D), and Machine Learning (5E).
6. **Backtesting:** Historical simulation runs, cumulative equity curves, drawdown series, and Indian cost models.
7. **Portfolio & Risk:** Asset allocations, gross/net exposures, and Pre-Trade RiskGate invariant limits.
8. **Market Making:** Avellaneda-Stoikov quoting ladder, inventory reservation, queue priority, and markout drift.
9. **Options Analytics:** European BSM / CRR pricing calculator, analytical Greeks ($\Delta, \Gamma, \Theta, \nu, \rho$), and IV surface grid.
10. **ML Registry:** Model manifests, feature sets, PurgedKFold cross-validation metrics, and Kolmogorov-Smirnov drift diagnostics.
11. **Data Infrastructure:** Feed quality monitoring, message counters, sequence gap detection, and alerts log.
12. **Experiment Tracker:** Persisted research hypotheses, code git versions, dataset provenance, and validation results.
13. **Audit Logs:** Immutable chronological audit trail with category filtering (SYSTEM, STRATEGY, PAPER_TRADING, RISK).
14. **Settings:** Preferences (INR currency, Asia/Kolkata timezone, 2s refresh) and structural safety guarantees.

---

## 4. Verification Evidence

- **Frontend Tests:** 2 tests passed via Vitest (`npm test` in `dashboard/`).
- **Backend API Integration Tests:** 5 passed in 3.55s (`tests/unit/test_api_foundation.py` and `tests/integration/test_dashboard_routes.py`).
- **Frontend Production Build:** Built in 3.31s (`dist/index.html` + asset bundle).
- **Full Test Suite:** **1,421 passed in 96.58s** across all 7 Phases.
- **Static Security Scan:** **258 files scanned, 0 findings** (`scripts/scan_current.py`).
- **Code Quality:** Ruff lint clean, Ruff format clean (**258 files**).
- **Command Line Launch:** `quantum dashboard --host 127.0.0.1 --port 8000`.
