# QUANTUM Dashboard & Research Terminal API Specification

**Base URL:** `http://127.0.0.1:8000/api/v1`  
**WebSocket URL:** `ws://127.0.0.1:8000/ws/live`  
**Binding:** `127.0.0.1` (Localhost-Only)

---

## 1. Authentication & Session

- `POST /auth/login`: Authenticate local researcher and receive a session token.
- `GET /auth/me`: Retrieve current researcher profile and permissions (`FULL_PAPER_TRADING`).

## 2. Core Monitoring Endpoints

- `GET /health`: Overall system health and live execution unavailability status.
- `GET /dashboard/overview`: Canonical portfolio NAV, cash balance, P&L, strategy counts, feed health, and system status.
- `GET /market/watchlist`: Monitored instruments (`NSE:RELIANCE`, `NSE:TCS`, `NSE:INFY`, `NSE:HDFCBANK`) with mid prices and spreads.
- `GET /market/quotes`: Current top-of-book prices across all active feeds.
- `GET /market/history/{instrument}?bars=N`: Historical OHLC bars for candlestick charting.
- `GET /data-health/status`: Feed quality status, message counts, sequence gaps, and silence thresholds.
- `GET /data-health/alerts`: Chronological log of feed quality warnings.

## 3. Strategy & Execution Endpoints

- `GET /strategies/list`: Catalogue of registered paper trading strategies.
- `POST /strategies/{strategy_id}/start`: Set strategy execution state to `RUNNING`.
- `POST /strategies/{strategy_id}/pause`: Set strategy execution state to `PAUSED`.
- `POST /strategies/{strategy_id}/stop`: Set strategy execution state to `STOPPED`.
- `GET /paper/portfolio`: Current paper broker positions, cash, fees, and mark-to-market NAV.
- `GET /paper/orders`: Historical and resting paper orders (`PAPER:ORD:`).
- `GET /paper/fills`: Simulated fills with prices, quantities, and regulatory transaction fees.
- `POST /paper/order/submit`: Submit a paper order through the Pre-Trade RiskGate into the local `PaperBroker`.
- `POST /paper/order/cancel/{order_id}`: Cancel an active resting paper order.

## 4. Risk & Safety Endpoints

- `GET /risk/status`: Risk limits, current gross exposure, open orders count, and suspension status.
- `POST /risk/kill_switch`: Emergency global kill switch. Suspends all trading and cancels all resting orders.

## 5. Quantitative Research & Analytics Endpoints

- `GET /research/summary`: Research module overview.
- `GET /research/stat_arb`: Cointegration metrics, hedge ratios, spread half-lives, and z-scores.
- `GET /research/microstructure`: Book imbalance, order flow imbalance (OFI), and Kyle's lambda.
- `GET /research/options`: BSM European benchmark pricing and analytical Greeks.
- `GET /research/ml`: Feature importance, cross-validation metrics, and deflated Sharpe ratio.
- `GET /backtests/runs`: Historical event-driven backtest runs and Sharpe ratios.
- `GET /backtests/runs/{run_id}`: Detailed backtest equity curves and drawdowns.
- `POST /options/price`: Calculate BSM price and analytical Greeks for custom parameters.
- `GET /options/surface`: Implied volatility surface grid across strikes and maturities.
- `GET /ml/models`: Registered ML model artifacts in the model registry.
- `GET /ml/drift`: Kolmogorov-Smirnov feature drift p-values and status.
- `GET /experiments/list`: Persisted research runs from SQLite experiment database.
- `GET /audit/logs?limit=N`: Immutable chronological audit logs.

## 6. Live Streaming WebSocket

- Endpoint: `ws://127.0.0.1:8000/ws/live`
- Message format: JSON
- Dispatches:
  - `{"type": "MARKET_TICK", "quotes": {"NSE:RELIANCE": 2500.5, ...}}`
  - Heartbeat ping/pong response.
