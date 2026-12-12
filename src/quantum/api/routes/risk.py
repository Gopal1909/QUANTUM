"""Risk management and emergency kill-switch routes."""

from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import BaseModel

from quantum.api.state import get_app_state

router = APIRouter(prefix="/risk", tags=["Risk Management"])


class KillSwitchRequest(BaseModel):
    reason: str = "Manual emergency operator activation"


@router.get("/status")
def get_risk_status():
    state = get_app_state()
    report = state.paper_engine.generate_report()
    return {
        "strategy_suspended": report["strategy_suspended"],
        "suspension_reason": report["suspension_reason"],
        "feed_healthy": report["feed_healthy"],
        "risk_limits": {
            "max_order_quantity": state.risk_limits.max_order_quantity,
            "max_order_notional": state.risk_limits.max_order_notional,
            "max_position_weight": state.risk_limits.max_position_weight,
            "max_gross_exposure": state.risk_limits.max_gross_exposure,
        },
        "open_orders": report["open_orders_count"],
        "positions": report["positions"],
    }


@router.post("/kill_switch")
def trigger_kill_switch(req: KillSwitchRequest):
    state = get_app_state()
    cancelled = state.paper_engine.trigger_kill_switch(req.reason, datetime.now(UTC))
    state.record_audit(
        "RISK", "KILL_SWITCH", f"Kill switch triggered: {req.reason}. Cancelled {cancelled} orders."
    )
    return {
        "status": "HALTED",
        "reason": req.reason,
        "cancelled_orders": cancelled,
        "strategy_suspended": True,
    }
