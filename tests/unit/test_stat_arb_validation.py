import numpy as np
import pandas as pd

from quantum.data import DataBatch
from tests.unit.test_stat_arb_discovery import make_cointegrated_universe


def test_walk_forward_stat_arb_runs_disjoint_holdouts():
    from datetime import UTC, datetime

    from quantum.data.models import Provenance
    from quantum.strategies.stat_arb.validation import walk_forward_stat_arb

    frame = make_cointegrated_universe(periods=100, seed=42)
    prov = Provenance(
        source="synthetic", license="CC0-1.0", retrieved_at=datetime.now(UTC), synthetic=True
    )
    batch = DataBatch(frame, prov)

    wf_result = walk_forward_stat_arb(
        batch=batch,
        train_size=40,
        test_size=15,
        gap=1,
        min_correlation=0.6,
        max_coint_pvalue=0.1,
    )

    assert wf_result["selection"] == "WALK_FORWARD_COINTEGRATION_SELECTION"
    assert len(wf_result["folds"]) >= 2
    for fold in wf_result["folds"]:
        assert fold["train_end"] < fold["test_start"]
        assert "pairs_discovered" in fold
        assert "metrics" in fold


def test_parameter_sensitivity_grid():
    from quantum.strategies.stat_arb.validation import parameter_sensitivity_stat_arb

    rng = np.random.default_rng(42)
    n = 100
    dates = pd.date_range("2024-01-01", periods=n, freq="D", tz="Asia/Kolkata")
    w = 100.0 + np.cumsum(rng.normal(0, 1, n))
    noise = np.zeros(n)
    for t in range(1, n):
        noise[t] = 0.5 * noise[t - 1] + rng.normal(0, 1)

    s_a = pd.Series(w + noise, index=dates)
    s_b = pd.Series(w, index=dates)

    grid = parameter_sensitivity_stat_arb(
        prices_a=s_a,
        prices_b=s_b,
        entry_z_grid=[1.5, 2.0],
        exit_z_grid=[0.0, 0.5],
    )
    assert len(grid) == 4
    assert {"entry_z", "exit_z", "net_pnl", "sharpe", "max_drawdown"} <= set(grid.columns)


def test_capacity_and_liquidity_diagnostics():
    from quantum.strategies.stat_arb.validation import capacity_and_liquidity_diagnostics

    dates = pd.date_range("2024-01-01", periods=20, freq="D", tz="Asia/Kolkata")
    volumes = pd.Series(
        [100000.0] * 20, index=dates
    )  # ADV = 100,000 shares at 100 = 10,000,000 notional
    prices = pd.Series([100.0] * 20, index=dates)

    trade_notionals = [200000.0, 400000.0, 1500000.0]  # 2%, 4%, 15% of ADV
    diag = capacity_and_liquidity_diagnostics(
        trade_notionals=trade_notionals,
        volumes=volumes,
        prices=prices,
        max_participation_pct=0.05,
    )
    assert diag["avg_daily_volume_notional"] == 10000000.0
    assert diag["max_recommended_trade_notional"] == 500000.0
    assert diag["breaches"] == 1
