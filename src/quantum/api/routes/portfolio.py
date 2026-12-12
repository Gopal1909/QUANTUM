"""Portfolio and asset allocation analytics routes."""

from fastapi import APIRouter

from quantum.api.state import get_app_state

router = APIRouter(prefix="/portfolio", tags=["Portfolio"])


@router.get("/summary")
def get_portfolio_summary():
    state = get_app_state()
    report = state.paper_engine.generate_report()
    nav = report["nav"]
    cash = report["cash"]
    positions = report["positions"]

    allocations = []
    for inst, qty in positions.items():
        px = state.paper_engine.latest_prices.get(inst, 0)
        notional = float(qty * px)
        weight = float(notional / nav) if nav > 0 else 0.0
        allocations.append(
            {
                "instrument": inst,
                "quantity": qty,
                "price": float(px),
                "notional": notional,
                "weight": weight,
            }
        )

    cash_weight = float(cash / nav) if nav > 0 else 1.0
    allocations.append(
        {
            "instrument": "CASH",
            "quantity": 1,
            "price": float(cash),
            "notional": float(cash),
            "weight": cash_weight,
        }
    )

    return {
        "nav": float(nav),
        "cash": float(cash),
        "gross_exposure": 1.0 - cash_weight,
        "net_exposure": 1.0 - cash_weight,
        "allocations": allocations,
    }
