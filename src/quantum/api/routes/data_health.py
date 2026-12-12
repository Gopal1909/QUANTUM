"""Data infrastructure and feed quality monitoring routes."""

from datetime import UTC, datetime

from fastapi import APIRouter

from quantum.api.state import get_app_state

router = APIRouter(prefix="/data-health", tags=["Data Infrastructure"])


@router.get("/status")
def get_data_health_status():
    state = get_app_state()
    mon = state.paper_engine.monitor
    now = datetime.now(UTC)
    is_healthy = mon.is_healthy(as_of=now)
    return {
        "feed_status": mon.status.value if hasattr(mon.status, "value") else str(mon.status),
        "is_healthy": is_healthy,
        "message_count": mon.message_count,
        "alerts_count": len(mon.alerts),
        "last_received_ts": str(mon.last_received_ts or ""),
        "max_stale_seconds": mon.max_stale.total_seconds(),
        "active_feeds": list(state.providers.keys()),
    }


@router.get("/alerts")
def get_recent_alerts():
    state = get_app_state()
    alerts = []
    for a in state.paper_engine.monitor.alerts[-20:]:
        alerts.append(
            {
                "alert_type": a.alert_type,
                "timestamp": str(a.timestamp),
                "message": a.message,
                "expected_sequence": a.expected_sequence,
                "observed_sequence": a.observed_sequence,
            }
        )
    return {"alerts": alerts}
