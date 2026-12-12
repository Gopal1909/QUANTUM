# QUANTUM Incident Response Plan

**Scope:** Operational Abnormalities, Risk Limit Breaches, Execution Latency, Security Events  
**Authority:** Quantitative Risk Manager & Systems Lead

---

## 1. Incident Severity Classification

- **SEV-1 (CRITICAL):** State corruption, reconciliation failure, runaway order loop, feed crossed book matching.
- **SEV-2 (HIGH):** Feed disconnection (>10s silence), repeated sequence gaps, daily drawdown breach (>1.5% NAV).
- **SEV-3 (MEDIUM):** Single-order rejection by RiskGate, high slippage (>10 bps above theoretical).
- **SEV-4 (LOW):** Transient UI rendering latency, minor metrics calculation delay.

---

## 2. Immediate Response Actions (SEV-1 & SEV-2)

1. **Step 1: Hit Emergency Kill Switch**
   - Click the red `KILL SWITCH` button on the top navigation bar of the dashboard.
   - Enter reason: `Operator intervention due to [SEV Level] incident`.
   - Confirm halt.
   - Or execute via terminal:
     ```powershell
     curl -X POST http://127.0.0.1:8000/api/v1/risk/kill_switch -H "Content-Type: application/json" -d "{\"reason\":\"SEV-1 Emergency Kill Switch\"}"
     ```
2. **Step 2: Verify Order Cancellation**
   - Query open orders: `curl http://127.0.0.1:8000/api/v1/paper/orders`
   - Confirm count of open/resting orders is exactly 0.
3. **Step 3: Preserve Audit Logs & Memory Dumps**
   - Copy `artifacts/dashboard_tape.jsonl` to `artifacts/incident_[TIMESTAMP].jsonl`.
   - Export audit logs from `GET /api/v1/audit/logs`.
4. **Step 4: Root Cause Investigation**
   - Inspect `TEST_REPORT.md` and `docs/RELIABILITY_AUDIT_8.md` for known edge cases.
   - Formulate regression test reproducing the failure.

---

## 3. Post-Incident Review Template

```markdown
# INCIDENT REPORT: [INCIDENT-ID]
- **Date & Time (IST):** 
- **Severity Level:** SEV-1 / SEV-2 / SEV-3
- **Duration of Outage:** 
- **Impact on Simulated Portfolio NAV:** ₹ [Amount]
- **Root Cause Analysis (5 Whys):**
- **Corrective Actions Taken:**
- **Regression Test Added:** tests/regression/test_incident_[ID].py
- **Sign-off:** CTO & Risk Manager
```
