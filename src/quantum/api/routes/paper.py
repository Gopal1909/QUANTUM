"""Paper trading terminal routes: orders, fills, positions, cash, and submission."""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from quantum.api.state import get_app_state
from quantum.execution.models import Order, OrderType, Side

router = APIRouter(prefix="/paper", tags=["Paper Trading"])


class SubmitPaperOrderRequest(BaseModel):
    instrument: str
    side: Side
    quantity: int
    order_type: OrderType = OrderType.MARKET
    limit_price: float | None = None
    stop_price: float | None = None
    strategy: str = "MANUAL_TERMINAL"


@router.get("/portfolio")
def get_paper_portfolio():
    state = get_app_state()
    report = state.paper_engine.generate_report()
    return report


@router.get("/orders")
def get_paper_orders():
    state = get_app_state()
    orders = []
    for p_ord in state.paper_engine.broker.order_history:
        orders.append(
            {
                "paper_order_id": p_ord.paper_order_id,
                "client_order_id": p_ord.order.order_id,
                "strategy": p_ord.order.strategy,
                "instrument": str(p_ord.order.instrument),
                "side": str(p_ord.order.side),
                "quantity": p_ord.order.quantity,
                "filled_quantity": p_ord.filled_quantity,
                "remaining_quantity": p_ord.remaining_quantity,
                "status": p_ord.status,
                "submission_time": p_ord.submission_time.isoformat(),
                "total_fees": float(p_ord.total_fees),
                "rejection_reason": p_ord.rejection_reason,
            }
        )
    return {"orders": orders}


@router.get("/fills")
def get_paper_fills():
    state = get_app_state()
    fills = []
    for f in state.paper_engine.broker.fills:
        fills.append(
            {
                "fill_id": f.fill_id,
                "paper_order_id": f.paper_order_id,
                "instrument": f.instrument,
                "side": str(f.side),
                "quantity": f.quantity,
                "fill_price": float(f.fill_price),
                "fee": float(f.fee),
                "fill_ts": f.fill_ts.isoformat(),
                "execution_policy": f.execution_policy,
            }
        )
    return {"fills": fills}


@router.post("/order/submit")
def submit_paper_order(req: SubmitPaperOrderRequest):
    state = get_app_state()
    now = datetime.now(UTC)
    order_id = f"DASH:ORD:{len(state.paper_engine.broker.order_history) + 1:04d}"

    try:
        order = Order(
            order_id=order_id,
            strategy=req.strategy,
            instrument=req.instrument,
            side=req.side,
            quantity=req.quantity,
            submitted_at=now,
            order_type=req.order_type,
            limit_price=req.limit_price,
            stop_price=req.stop_price,
        )
        paper_order = state.paper_engine.submit_order(order)
        state.record_audit(
            "PAPER_TRADING",
            "SUBMIT_ORDER",
            f"Submitted {paper_order.paper_order_id} {req.side} {req.quantity} {req.instrument}",
        )
        return {
            "status": "SUBMITTED",
            "paper_order_id": paper_order.paper_order_id,
            "order_status": paper_order.status,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/order/cancel/{paper_order_id}")
def cancel_paper_order(paper_order_id: str):
    state = get_app_state()
    success = state.paper_engine.cancel_order(paper_order_id, datetime.now(UTC))
    if not success:
        raise HTTPException(status_code=404, detail="Order not open or not found")
    state.record_audit("PAPER_TRADING", "CANCEL_ORDER", f"Cancelled {paper_order_id}")
    return {"status": "CANCELLED", "paper_order_id": paper_order_id}
