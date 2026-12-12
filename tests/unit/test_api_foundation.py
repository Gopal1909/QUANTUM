"""Unit tests for FastAPI backend foundation, authentication, and state management."""

from starlette.testclient import TestClient

from quantum.api.app import create_app


def test_api_health_and_overview_returns_canonical_data():
    app = create_app()
    with TestClient(app) as client:
        # Health check
        resp = client.get("/api/v1/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "HEALTHY"
        assert data["live_execution"] == "UNAVAILABLE"

        # Overview endpoint
        resp_overview = client.get("/api/v1/dashboard/overview")
        assert resp_overview.status_code == 200
        overview = resp_overview.json()
        assert "portfolio" in overview
        assert "market_status" in overview
        assert "system_health" in overview
        assert overview["portfolio"]["paper_capital"] > 0
        assert overview["live_execution"] == "UNAVAILABLE"


def test_api_authentication_flow_and_session_token():
    app = create_app()
    with TestClient(app) as client:
        # Login with default local researcher credentials
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": "researcher", "password": "quantum_local_password"},
        )
        assert resp.status_code == 200
        token_data = resp.json()
        assert "access_token" in token_data
        assert token_data["token_type"] == "bearer"

        token = token_data["access_token"]

        # Verify session
        resp_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert resp_me.status_code == 200
        assert resp_me.json()["username"] == "researcher"


def test_api_strictly_rejects_live_execution_requests():
    app = create_app()
    with TestClient(app) as client:
        # Attempting to post to any live execution route must be 403 / 404 forbidden
        resp = client.post("/api/v1/live/order", json={"instrument": "NSE:TCS", "quantity": 10})
        assert resp.status_code == 403
        data = resp.json()
        assert data["code"] == "LIVE_TRADING_DISABLED"
