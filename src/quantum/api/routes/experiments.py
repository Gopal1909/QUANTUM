"""Experiment tracking routes for research experiments and hypotheses."""

from fastapi import APIRouter

from quantum.api.state import get_app_state

router = APIRouter(prefix="/experiments", tags=["Experiments"])


@router.get("/list")
def list_experiments():
    state = get_app_state()
    runs = state.experiment_tracker.list_runs()
    formatted = []
    for r in runs:
        exp = r.get("experiment", {})
        formatted.append(
            {
                "run_id": r.get("run_id"),
                "strategy_name": exp.get("strategy_name", "UNKNOWN"),
                "code_version": exp.get("code_version", "v1.0.0"),
                "dataset_version": exp.get("dataset_version", "DATA:v1"),
                "created_at": r.get("created_at"),
                "status": r.get("status"),
            }
        )
    return {"experiments": formatted}
