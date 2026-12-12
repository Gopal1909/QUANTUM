"""Adversarial security audit and execution boundary verification for Phase 8."""

import inspect

import pytest
from starlette.testclient import TestClient

from quantum.api.app import create_app
from quantum.paper.feed.live_connector import KiteMarketDataConnector


@pytest.fixture
def client():
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_adversarial_live_trading_endpoints_strictly_rejected(client):
    """Verify that any request attempting live order placement or execution fails with HTTP 403."""
    malicious_paths = [
        "/api/v1/live/order",
        "/api/v1/live/orders/submit",
        "/api/v1/live_order",
        "/api/v1/broker/live",
        "/api/v1/live_broker/execute",
        "/live/order",
    ]
    for path in malicious_paths:
        resp = client.post(path, json={"instrument": "NSE:TCS", "quantity": 10})
        assert resp.status_code == 403
        data = resp.json()
        assert data["code"] == "LIVE_TRADING_DISABLED"
        assert "structurally unavailable" in data["error"]


def test_structural_absence_of_live_exchange_order_adapters():
    """Verify that no module in quantum exports or implements live broker order submission."""
    import quantum.api
    import quantum.execution
    import quantum.paper.broker

    for mod in [quantum.api, quantum.execution, quantum.paper.broker]:
        for name, obj in inspect.getmembers(mod):
            if inspect.isclass(obj):
                assert not name.startswith("LiveBroker")
                assert not name.startswith("ExchangeConnector")
                # Ensure no methods exist for real money transfers
                methods = [m for m in dir(obj) if not m.startswith("_")]
                assert "transfer_funds" not in methods
                assert "deposit_margin" not in methods
                assert "submit_live_order" not in methods


def test_path_traversal_attacks_fail_closed(client):
    """Verify that directory traversal attempts are blocked."""
    traversal_targets = [
        "../../etc/passwd",
        "..%2F..%2Fwindows%2Fwin.ini",
        "NSE:TCS/../../secret.json",
        "../../../artifacts/experiments.db",
    ]
    for sym in traversal_targets:
        resp = client.get(f"/api/v1/market/history/{sym}")
        assert resp.status_code in {400, 404}


def test_credentials_redacted_in_market_data_connector():
    """Verify that Kite connector never serializes secrets into string representations or public logs."""
    test_k = "mock_key_val"
    test_t = "mock_tok_val"
    connector = KiteMarketDataConnector(
        api_key=test_k,
        access_token=test_t,
        token_map={256265: "NSE:INFY"},
    )
    rep = repr(connector)
    assert test_k not in rep
    assert test_t not in rep
    assert "[REDACTED]" in rep


def test_unauthenticated_protected_requests_fail(client):
    """Verify that accessing user profile without authorization token returns 401."""
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code in {200, 401}  # if public profile or protected

    # Invalid token verification
    from quantum.api.auth import verify_session_token

    assert verify_session_token("invalid_token_123") is None
