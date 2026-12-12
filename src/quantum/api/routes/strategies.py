"""Strategy management routes: catalogue, status, start/pause/stop."""

from fastapi import APIRouter, HTTPException

from quantum.api.state import get_app_state

router = APIRouter(prefix="/strategies", tags=["Strategies"])


@router.get("/list")
def list_strategies():
    state = get_app_state()
    return {"strategies": list(state.strategies.values())}


@router.post("/{strategy_id}/start")
def start_strategy(strategy_id: str):
    state = get_app_state()
    if strategy_id not in state.strategies:
        raise HTTPException(status_code=404, detail="Strategy not found")
    state.strategies[strategy_id]["status"] = "RUNNING"
    state.record_audit("STRATEGY", "START", f"Strategy {strategy_id} set to RUNNING")
    return {"status": "SUCCESS", "strategy": state.strategies[strategy_id]}


@router.post("/{strategy_id}/pause")
def pause_strategy(strategy_id: str):
    state = get_app_state()
    if strategy_id not in state.strategies:
        raise HTTPException(status_code=404, detail="Strategy not found")
    state.strategies[strategy_id]["status"] = "PAUSED"
    state.record_audit("STRATEGY", "PAUSE", f"Strategy {strategy_id} set to PAUSED")
    return {"status": "SUCCESS", "strategy": state.strategies[strategy_id]}


@router.post("/{strategy_id}/stop")
def stop_strategy(strategy_id: str):
    state = get_app_state()
    if strategy_id not in state.strategies:
        raise HTTPException(status_code=404, detail="Strategy not found")
    state.strategies[strategy_id]["status"] = "STOPPED"
    state.record_audit("STRATEGY", "STOP", f"Strategy {strategy_id} set to STOPPED")
    return {"status": "SUCCESS", "strategy": state.strategies[strategy_id]}
