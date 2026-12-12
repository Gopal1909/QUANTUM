import numpy as np
import pandas as pd
import pytest


def make_cointegrated_universe(periods=150, seed=42):
    """Generate 3 synthetic instruments where A and B are cointegrated, C is independent."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2024-01-01 15:30:00", periods=periods, freq="D", tz="Asia/Kolkata")

    # Common random walk
    w = 100.0 + np.cumsum(rng.normal(0, 1, periods))

    # Asset A: 1.0 * w + stationary noise
    noise_a = np.zeros(periods)
    for t in range(1, periods):
        noise_a[t] = 0.6 * noise_a[t - 1] + rng.normal(0, 0.5)
    close_a = np.maximum(w + noise_a, 10.0)

    # Asset B: 2.0 * w + stationary noise (cointegrated with A)
    noise_b = np.zeros(periods)
    for t in range(1, periods):
        noise_b[t] = 0.6 * noise_b[t - 1] + rng.normal(0, 0.5)
    close_b = np.maximum(2.0 * w + noise_b, 10.0)

    # Asset C: independent random walk
    close_c = np.maximum(100.0 + np.cumsum(rng.normal(0, 1.5, periods)), 10.0)

    rows = []
    for inst, prices in [
        ("NSE:SYNTH_A", close_a),
        ("NSE:SYNTH_B", close_b),
        ("NSE:SYNTH_C", close_c),
    ]:
        for dt, p in zip(dates, prices, strict=True):
            rows.append(
                {
                    "instrument": inst,
                    "timestamp": dt,
                    "available_at": dt,
                    "open": float(p),
                    "high": float(p * 1.01),
                    "low": float(p * 0.99),
                    "close": float(p),
                    "volume": 10000,
                }
            )
    return pd.DataFrame(rows).sort_values(["instrument", "timestamp"]).reset_index(drop=True)


def test_discover_pairs_pit_selects_cointegrated_pair():
    from quantum.strategies.stat_arb.discovery import discover_pairs

    frame = make_cointegrated_universe(periods=150, seed=42)
    as_of = frame.timestamp.max()

    candidates = discover_pairs(
        frame=frame,
        as_of=as_of,
        lookback=120,
        min_correlation=0.7,
        max_coint_pvalue=0.05,
        max_half_life=40.0,
    )

    assert len(candidates) >= 1
    best = candidates[0]
    # Should identify pair A and B
    assert {best.asset_a, best.asset_b} == {"NSE:SYNTH_A", "NSE:SYNTH_B"}
    assert best.correlation > 0.7
    assert best.coint_pvalue < 0.05
    assert best.half_life > 0
    assert best.selection_mode == "POINT_IN_TIME"
    assert best.selected_at == as_of


def test_discover_pairs_enforces_point_in_time_no_future_leakage():
    from quantum.strategies.stat_arb.discovery import discover_pairs

    frame = make_cointegrated_universe(periods=150, seed=42)
    cutoff = frame.timestamp.unique()[80]

    # Future modification
    frame_modified = frame.copy()
    mask_future = frame_modified.timestamp > cutoff
    frame_modified.loc[mask_future, "close"] *= 5.0

    pairs_orig = discover_pairs(frame, as_of=cutoff, lookback=60)
    pairs_mod = discover_pairs(frame_modified, as_of=cutoff, lookback=60)

    assert len(pairs_orig) == len(pairs_mod)
    if pairs_orig:
        assert pairs_orig[0].coint_pvalue == pytest.approx(pairs_mod[0].coint_pvalue)
        assert pairs_orig[0].hedge_ratio == pytest.approx(pairs_mod[0].hedge_ratio)


def test_full_sample_discovery_has_unsafe_label():
    from quantum.strategies.stat_arb.discovery import discover_pairs_full_sample

    frame = make_cointegrated_universe(periods=150, seed=42)
    candidates = discover_pairs_full_sample(frame, min_correlation=0.5, max_coint_pvalue=0.1)
    for c in candidates:
        assert c.selection_mode == "FULL_SAMPLE_RESEARCH_UNSAFE_FOR_LIVE"
        assert c.selected_at is None


def test_rolling_pair_diagnostics_and_edge_cases():
    from quantum.strategies.stat_arb.discovery import discover_pairs, rolling_pair_diagnostics

    frame = make_cointegrated_universe(periods=100, seed=42)
    pivoted = frame.pivot(index="timestamp", columns="instrument", values="close")
    s_a = pivoted["NSE:SYNTH_A"]
    s_b = pivoted["NSE:SYNTH_B"]

    diag = rolling_pair_diagnostics(s_a, s_b, window=40, step=10)
    assert len(diag) > 0
    assert "correlation" in diag.columns
    assert "coint_pvalue" in diag.columns
    assert "hedge_ratio" in diag.columns
    assert "half_life" in diag.columns

    # Lookback validation
    with pytest.raises(ValueError, match="lookback"):
        discover_pairs(frame, as_of=frame.timestamp.max(), lookback=10)

    # Empty frame or single instrument returns empty list
    single_inst = frame.loc[frame.instrument == "NSE:SYNTH_A"]
    assert discover_pairs(single_inst, as_of=frame.timestamp.max()) == []
