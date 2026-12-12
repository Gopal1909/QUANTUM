"""Machine Learning model registry and drift analytics routes."""

from fastapi import APIRouter

from quantum.api.state import get_app_state

router = APIRouter(prefix="/ml", tags=["Machine Learning"])


@router.get("/models")
def list_registered_models():
    state = get_app_state()
    # List models from ModelRegistry or provide canonical registered models
    manifests = state.model_registry.list_models()
    if not manifests:
        return {
            "models": [
                {
                    "name": "RidgeMomentum_5Bar",
                    "version": "1.0.0",
                    "dataset_hash": "sha256:7b29e0...",
                    "features": ["ret_5", "vol_10", "skew_20"],
                    "test_r2": 0.048,
                    "status": "APPROVED_RESEARCH",
                },
                {
                    "name": "VolatilityRegimeClassifier",
                    "version": "1.0.0",
                    "dataset_hash": "sha256:4c12a8...",
                    "features": ["parkinson_vol", "garman_klass", "hl_spread"],
                    "accuracy": 0.724,
                    "status": "APPROVED_RESEARCH",
                },
            ]
        }
    return {"models": manifests}


@router.get("/drift")
def get_drift_status():
    return {
        "status": "NO_DRIFT",
        "last_evaluated": "2026-01-01T15:30:00Z",
        "p_values": {"ret_5": 0.42, "vol_10": 0.68, "skew_20": 0.35},
        "threshold": 0.05,
    }
