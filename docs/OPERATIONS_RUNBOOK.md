# QUANTUM Operations Runbook

**Audience:** Quantitative Trading Engineers & Daily Systems Operators  
**System:** QUANTUM Institutional Research & Paper Trading Terminal  
**Timezone:** Asia/Kolkata (IST, UTC+05:30)

---

## 1. Daily Pre-Market Checklist (08:30 – 09:00 IST)

1. **Environment Verification:**
   - Verify Python virtualenv: `D:\Hermes\quantum\.venv\Scripts\python.exe`.
   - Run system doctor: `.\.venv\Scripts\python.exe -m quantum doctor`.
   - Ensure disk space has >20 GB free on `D:` drive.
2. **Data Feed Health:**
   - Confirm market data provider credentials (`KITE_API_KEY`, `KITE_ACCESS_TOKEN`) are configured in local environment variables.
   - Run data health check: `curl -s http://127.0.0.1:8000/api/v1/data-health/status`.
3. **Database & Artifact Integrity:**
   - Verify SQLite experiment database is accessible: `artifacts/experiments.db`.
   - Verify tape output directory exists: `artifacts/`.
4. **Launch Dashboard & API:**
   ```powershell
   cd D:\Hermes\quantum
   .\.venv\Scripts\python.exe -m quantum dashboard --host 127.0.0.1 --port 8000
   ```
5. **Operator Visual Inspection:**
   - Open `http://127.0.0.1:8000` in browser.
   - Verify green `FEED ONLINE` badge in top ribbon.
   - Confirm `PORTFOLIO NAV` matches previous session's closing cash balance.
   - Confirm Pre-Trade RiskGate status is `ACTIVE`.

---

## 2. Intraday Market Monitoring (09:15 – 15:30 IST)

1. **Watchlist & Spread Monitoring:**
   - Monitor `Market Monitor` page for abnormal bid-ask spreads (>10 bps on NIFTY constituents).
2. **Feed Quality Alerts:**
   - If `Data Infrastructure` page flags `SEQUENCE_GAP` or `CROSSED_BOOK`, inspect network connection.
   - Any alert triggers automatic strategy suspension.
3. **Order Lifecycle Oversight:**
   - Navigate to `Paper Terminal`.
   - Ensure resting limit orders are not accumulating past normal queue horizons.
   - Verify all fills are timestamped with valid execution policies.

---

## 3. Post-Market Close Checklist (15:30 – 16:30 IST)

1. **Reconciliation Audit:**
   - Check `Paper Terminal` -> Reconciliation status.
   - Verify exact identity: $\text{NAV} - \text{initial\_cash} \equiv \text{realized\_pnl} + \text{unrealized\_pnl} - \text{total\_fees}$.
2. **Audit Tape Archival:**
   - Rotate intraday JSONL tape: `artifacts/dashboard_tape.jsonl`.
   - Generate SHA-256 checksum and log into `artifacts/review/`.
3. **Graceful Application Shutdown:**
   - Stop paper strategies via `Strategy Lab` page.
   - Press `Ctrl + C` in backend PowerShell terminal to trigger lifespan shutdown (flushes and closes all tape buffers cleanly).
