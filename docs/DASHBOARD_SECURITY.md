# QUANTUM Dashboard Security & Isolation Architecture

## 1. Execution Isolation & Paper-Live Boundary

A core principle of QUANTUM is that **LIVE TRADING MUST REMAIN STRUCTURALLY UNAVAILABLE**.

To enforce this at the dashboard application tier:
1. **Middleware Rejection:** The FastAPI backend includes `block_live_execution_middleware`, which intercepts any request path matching `/live` or containing `live_order` / `live_broker` and immediately returns `403 Forbidden` with error code `LIVE_TRADING_DISABLED`.
2. **Sole Execution Destination:** The only broker instantiated or referenced by the API state is the local `PaperBroker`. There is no live broker adapter or fallback route.
3. **Identifier Scoping:** All submitted orders carry the explicit `PAPER:ORD:` prefix, and all fills carry `FILL:PAPER:`.
4. **Pre-Trade Risk Gate:** Every paper order submitted via the API must pass through `PaperTradingEngine.submit_order`, validating funded cash, maximum order quantity, maximum order notional, and maximum position weight.

---

## 2. Local Network Security & Host Binding

1. **Localhost-Only Default:** The API server and CLI bind exclusively to `127.0.0.1` (`localhost`). It does not bind to `0.0.0.0` or expose public network interfaces.
2. **CORS Restrictions:** Allowed origins in the CORS middleware are strictly whitelisted to local loopback addresses:
   - `http://localhost:5173` (Vite dev server)
   - `http://127.0.0.1:5173`
   - `http://localhost:8000` (FastAPI production server)
   - `http://127.0.0.1:8000`
3. **Path Traversal Protection:** All file paths accessed for model artifacts or dataset stores are validated using `resolve()` and checked against project base directory boundaries.

---

## 3. Credential & Secret Management

1. **No Credentials in Frontend:** The frontend contains zero API keys, broker secrets, or access tokens.
2. **Environment Isolation:** Provider tokens (such as Kite Connect credentials) are read exclusively from environment variables on the backend and are redacted (`[REDACTED]`) in all logs and serialized responses.
3. **Session Authentication:** Protected management routes utilize cryptographic session tokens issued upon local verification.

---

## 4. Emergency Kill Switch Architecture

The dashboard provides a dedicated global kill switch:
1. Accessible from the top header of any page.
2. Prompts the operator with a confirmation dialog and requires a mandatory reason/note.
3. Transmits `POST /api/v1/risk/kill_switch`.
4. The engine halts all active paper strategies, cancels all open and resting orders in the broker, and logs an immutable audit event.
