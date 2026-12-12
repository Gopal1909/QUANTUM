import json
import subprocess
import sys
from datetime import UTC, datetime

from quantum.data import DataBatch, DatasetStore
from quantum.data.models import Provenance
from tests.unit.test_stat_arb_discovery import make_cointegrated_universe


def test_cli_stat_arb_pairs_and_walk_forward(tmp_path):
    frame = make_cointegrated_universe(periods=120, seed=42)
    prov = Provenance(
        source="synthetic", license="CC0-1.0", retrieved_at=datetime.now(UTC), synthetic=True
    )
    store_path = tmp_path / "store"
    store = DatasetStore(store_path)
    version = store.write(DataBatch(frame, prov))

    # 1. Test stat-arb-pairs
    cmd_pairs = [
        sys.executable,
        "-m",
        "quantum",
        "stat-arb-pairs",
        "--store",
        str(store_path),
        "--version",
        version,
        "--lookback",
        "90",
        "--min-correlation",
        "0.6",
    ]
    res_pairs = subprocess.run(cmd_pairs, capture_output=True, text=True)
    assert res_pairs.returncode == 0, res_pairs.stderr
    pairs_data = json.loads(res_pairs.stdout)
    assert len(pairs_data) >= 1
    assert pairs_data[0]["selection_mode"] == "POINT_IN_TIME"
    assert "NSE:SYNTH_A" in [pairs_data[0]["asset_a"], pairs_data[0]["asset_b"]]

    # 2. Test stat-arb-walk
    cmd_walk = [
        sys.executable,
        "-m",
        "quantum",
        "stat-arb-walk",
        "--store",
        str(store_path),
        "--version",
        version,
        "--train-size",
        "40",
        "--test-size",
        "15",
        "--gap",
        "1",
    ]
    res_walk = subprocess.run(cmd_walk, capture_output=True, text=True)
    assert res_walk.returncode == 0, res_walk.stderr
    walk_data = json.loads(res_walk.stdout)
    assert walk_data["selection"] == "WALK_FORWARD_COINTEGRATION_SELECTION"
    assert len(walk_data["folds"]) >= 2
