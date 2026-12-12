"""Integration tests for all 14 institutional dashboard API route groups."""

from starlette.testclient import TestClient

from quantum.api.app import create_app


def test_all_14_terminal_page_apis():
    app = create_app()
    with TestClient(app) as client:
        # 1. Overview
        r = client.get("/api/v1/dashboard/overview")
        assert r.status_code == 200
        assert r.json()["portfolio"]["paper_capital"] > 0

        # 2. Market Monitor
        r = client.get("/api/v1/market/watchlist")
        assert r.status_code == 200
        assert len(r.json()["watchlist"]) >= 4

        r = client.get("/api/v1/market/quotes")
        assert r.status_code == 200
        assert "NSE:RELIANCE" in r.json()["quotes"]

        r = client.get("/api/v1/market/history/NSE:TCS")
        assert r.status_code == 200
        assert len(r.json()["bars"]) == 50

        # 3. Strategy Lab
        r = client.get("/api/v1/strategies/list")
        assert r.status_code == 200
        assert len(r.json()["strategies"]) >= 3

        r = client.post("/api/v1/strategies/STAT_ARB_PAIR_01/pause")
        assert r.status_code == 200
        assert r.json()["strategy"]["status"] == "PAUSED"

        r = client.post("/api/v1/strategies/STAT_ARB_PAIR_01/start")
        assert r.status_code == 200
        assert r.json()["strategy"]["status"] == "RUNNING"

        # 4. Paper Trading
        r = client.get("/api/v1/paper/portfolio")
        assert r.status_code == 200

        r = client.get("/api/v1/paper/orders")
        assert r.status_code == 200

        r = client.get("/api/v1/paper/fills")
        assert r.status_code == 200

        r = client.post(
            "/api/v1/paper/order/submit",
            json={"instrument": "NSE:TCS", "side": "BUY", "quantity": 5},
        )
        assert r.status_code == 200
        assert r.json()["paper_order_id"].startswith("PAPER:ORD:")

        # 5. Quantitative Research Hub
        r = client.get("/api/v1/research/summary")
        assert r.status_code == 200
        assert len(r.json()["modules"]) == 5

        r = client.get("/api/v1/research/stat_arb")
        assert r.status_code == 200

        r = client.get("/api/v1/research/microstructure")
        assert r.status_code == 200

        r = client.get("/api/v1/research/options")
        assert r.status_code == 200

        r = client.get("/api/v1/research/ml")
        assert r.status_code == 200

        # 6. Backtests
        r = client.get("/api/v1/backtests/runs")
        assert r.status_code == 200
        assert len(r.json()["runs"]) >= 2

        r = client.get("/api/v1/backtests/runs/BT:MOM:2026:01")
        assert r.status_code == 200
        assert len(r.json()["equity_curve"]) == 30

        # 7. Portfolio & Risk
        r = client.get("/api/v1/portfolio/summary")
        assert r.status_code == 200
        assert "allocations" in r.json()

        r = client.get("/api/v1/risk/status")
        assert r.status_code == 200
        assert "risk_limits" in r.json()

        # 8. Options Analytics
        r = client.post(
            "/api/v1/options/price",
            json={
                "spot": 100.0,
                "strike": 100.0,
                "time_to_maturity": 0.25,
                "rate": 0.05,
                "volatility": 0.20,
                "is_call": True,
            },
        )
        assert r.status_code == 200
        assert r.json()["theoretical_price"] > 0
        assert "delta" in r.json()["greeks"]

        r = client.get("/api/v1/options/surface")
        assert r.status_code == 200
        assert len(r.json()["surface"]) == 4

        # 9. ML Registry
        r = client.get("/api/v1/ml/models")
        assert r.status_code == 200

        r = client.get("/api/v1/ml/drift")
        assert r.status_code == 200

        # 10. Data Infrastructure Health
        r = client.get("/api/v1/data-health/status")
        assert r.status_code == 200

        r = client.get("/api/v1/data-health/alerts")
        assert r.status_code == 200

        # 11. Experiments Tracker
        r = client.get("/api/v1/experiments/list")
        assert r.status_code == 200

        # 12. Audit Logs
        r = client.get("/api/v1/audit/logs")
        assert r.status_code == 200
        assert len(r.json()["logs"]) >= 1

        # 13. Emergency Kill Switch
        r = client.post("/api/v1/risk/kill_switch", json={"reason": "Test emergency halt"})
        assert r.status_code == 200
        assert r.json()["status"] == "HALTED"

        # Verify strategy is suspended in risk status
        r = client.get("/api/v1/risk/status")
        assert r.json()["strategy_suspended"] is True


def test_fastapi_serves_frontend_spa_and_assets():
    app = create_app()
    with TestClient(app) as client:
        r = client.get("/")
        assert r.status_code == 200
        assert "QUANTUM" in r.text
        assert "root" in r.text
