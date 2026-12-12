# QUANTUM Disaster Recovery & Business Continuity Plan

**Severity Scope:** Process Crash, Data Corruption, Feed Severance, Host Failure  
**Recovery Objective:** Zero Portfolio State Loss, Deterministic Tape Replay

---

## 1. Disaster Recovery Classification

| Disaster Scenario | Impact | Recovery Objective (RTO / RPO) | Primary Recovery Procedure |
|---|---|---|---|
| **Process Crash (FastAPI / Engine)** | In-memory quote cache dropped; order state unrefreshed | RTO < 30 seconds; RPO = 0 (disk tape intact) | Re-launch backend service; re-initialize state from last tape snapshot. |
| **Market Data Disconnection** | Missing ticks, feed silence | RTO < 10 seconds; RPO = 0 | Feed monitor triggers automatic `DEGRADED` status; halts strategies and cancels resting limit orders. |
| **Audit Tape Write Interruption** | Partial JSON line written to disk | RTO < 2 minutes; RPO < 1 event | Trim corrupted trailing line; re-run `ReplayFeedConnector.from_file()` to verify tape continuity. |
| **Hardware / OS Host Failure** | Local workstation unavailable | RTO < 15 minutes; RPO = previous tape backup | Restore project repository and virtualenv on backup workstation; re-import backed-up `artifacts/`. |

---

## 2. Step-by-Step Restoration Procedures

### Scenario A: Unclean Engine Shutdown / Crash Recovery
1. Identify the latest event tape: `artifacts/dashboard_tape.jsonl`.
2. Inspect the file tail to verify JSON completeness:
   ```powershell
   Get-Content artifacts/dashboard_tape.jsonl -Tail 5
   ```
3. Run forensic tape replayer test to confirm zero corruption:
   ```powershell
   .\.venv\Scripts\python.exe -c "from quantum.paper.feed.replay import ReplayFeedConnector; rep = ReplayFeedConnector.from_file('artifacts/dashboard_tape.jsonl'); print(f'Tape valid: {len(list(rep.stream()))} events')"
   ```
4. Restart dashboard service:
   ```powershell
   .\.venv\Scripts\python.exe -m quantum dashboard --host 127.0.0.1 --port 8000
   ```
5. Trigger manual reconciliation check via `GET /api/v1/paper/portfolio`.

### Scenario B: Emergency Kill Switch Recovery
When trading is suspended via the Kill Switch:
1. All resting orders in `PaperBroker.open_orders` have been cancelled immediately.
2. The engine remains suspended (`_strategy_suspended = True`).
3. To reset the engine after diagnosing the cause:
   - Identify the suspension reason in `GET /api/v1/risk/status`.
   - Ensure the feed is healthy (`GET /api/v1/data-health/status`).
   - Re-start approved strategies individually from `Strategy Lab`.
