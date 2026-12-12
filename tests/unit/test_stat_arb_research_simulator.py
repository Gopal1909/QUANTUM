import numpy as np
import pandas as pd
import pytest


def make_series(values):
    dates = pd.date_range("2024-01-01", periods=len(values), freq="D", tz="Asia/Kolkata")
    return pd.Series(values, index=dates)


def test_research_pairs_simulator_tracks_long_short_pnl_and_borrow_fees():
    from quantum.strategies.stat_arb.research_simulator import ResearchPairsSimulator

    rng = np.random.default_rng(42)
    n = 100
    w = 100.0 + np.cumsum(rng.normal(0, 1, n))
    # Spread reverts around 0
    noise = np.zeros(n)
    for t in range(1, n):
        noise[t] = 0.5 * noise[t - 1] + rng.normal(0, 1)

    # Asset A and B
    p_a = make_series(w + noise)
    p_b = make_series(w)

    sim = ResearchPairsSimulator(
        initial_cash=100000.0,
        lookback=20,
        entry_z=1.5,
        exit_z=0.5,
        borrow_fee_bps=300.0,  # 3% per year
        transaction_cost_bps=10.0,
    )
    result = sim.run(p_a, p_b, hedge_ratio=1.0)

    assert result["result_class"] == "RESEARCH_ONLY_LONG_SHORT_SIMULATION"
    assert "NOT supported in live long-only cash execution" in result["limitation"]
    assert "net_pnl" in result
    assert "gross_pnl" in result
    assert "borrow_fees" in result
    assert "transaction_costs" in result
    assert result["borrow_fees"] >= 0.0
    assert result["transaction_costs"] >= 0.0
    assert result["net_pnl"] == pytest.approx(
        result["gross_pnl"] - result["borrow_fees"] - result["transaction_costs"]
    )
    assert len(result["equity_curve"]) == n - 20
