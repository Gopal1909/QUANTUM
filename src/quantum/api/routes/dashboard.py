"""Dashboard Overview API routes providing canonical high-level system metrics."""

from fastapi import APIRouter

from quantum.api.state import get_app_state

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/overview")
def get_overview_metrics():
    state = get_app_state()
    return state.get_overview()
