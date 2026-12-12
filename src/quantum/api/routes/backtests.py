"""Backtesting analytics routes."""

from fastapi import APIRouter

router = APIRouter(prefix="/backtests", tags=["Backtests"])


@router.get("/runs")
def list_backtest_runs():
    return {
        "runs": [
            {
                "run_id": "BT:MOM:2026:01",
                "strategy": "Time-Series Momentum",
                "universe": "NIFTY50",
                "sharpe_ratio": 1.84,
                "max_drawdown": 0.082,
                "win_rate": 0.584,
                "total_return": 0.245,
                "status": "COMPLETED",
            },
            {
                "run_id": "BT:STATARB:2026:02",
                "strategy": "Cointegration Pairs",
                "universe": "NIFTY_LIQUID_PAIRS",
                "sharpe_ratio": 2.12,
                "max_drawdown": 0.045,
                "win_rate": 0.632,
                "total_return": 0.187,
                "status": "COMPLETED",
            },
        ]
    }


@router.get("/runs/{run_id}")
def get_backtest_details(run_id: str):
    return {
        "run_id": run_id,
        "equity_curve": [
            {"date": f"2026-01-{i:02d}", "equity": 100000 * (1 + 0.005 * i)} for i in range(1, 31)
        ],
        "drawdown_curve": [
            {"date": f"2026-01-{i:02d}", "drawdown": -0.01 * (i % 5)} for i in range(1, 31)
        ],
        "monthly_returns": {"Jan": 0.045, "Feb": 0.032, "Mar": -0.012},
    }
