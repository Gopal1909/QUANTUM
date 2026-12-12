"""Audit log routes providing immutable chronological system actions."""

from fastapi import APIRouter

from quantum.api.state import get_app_state

router = APIRouter(prefix="/audit", tags=["Audit"])


@router.get("/logs")
def get_audit_logs(limit: int = 100):
    state = get_app_state()
    return {"logs": state.audit_events[-limit:]}
