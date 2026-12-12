"""Tests for Greek P&L attribution and scenario stress testing."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from quantum.research.options.attribution import (
    greek_pnl_attribution,
    stress_test_portfolio,
)
from quantum.research.options.models import OptionContract

T0 = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)


def make_call_contract(strike=100, days=365):
    return OptionContract(
        contract_id="TEST:CALL_100",
        underlying="TEST:SPOT",
        option_type="CALL",
        strike=Decimal(str(strike)),
        expiry=T0 + timedelta(days=days),
        exercise_style="EUROPEAN",
        settlement="CASH",
        multiplier=Decimal("1"),
        lot_size=1,
        tick_size=Decimal("0.05"),
        currency="INR",
    )


def test_greek_attribution_small_shock_reconciles_with_unexplained_residual():
    """For small parameter shifts, Taylor expansion closely approximates actual price change."""
    # S=100 -> 101 (+1), vol=0.20 -> 0.205 (+0.005), rate=0.05 -> 0.05, t=1.0 -> 0.99 (0.01 yr elapsed)
    attr = greek_pnl_attribution(
        spot_start=100.0,
        spot_end=101.0,
        vol_start=0.20,
        vol_end=0.205,
        rate_start=0.05,
        rate_end=0.05,
        time_start=1.0,
        time_end=0.99,
        strike=100.0,
        option_type="CALL",
        dividend=0.0,
    )

    actual_change = attr["actual_change"]
    delta_pnl = attr["delta_pnl"]
    gamma_pnl = attr["gamma_pnl"]
    theta_pnl = attr["theta_pnl"]
    vega_pnl = attr["vega_pnl"]
    rho_pnl = attr["rho_pnl"]
    residual = attr["residual"]

    # Sum of components + residual must identically equal actual_change
    total_attributed = delta_pnl + gamma_pnl + theta_pnl + vega_pnl + rho_pnl
    assert total_attributed + residual == pytest.approx(actual_change, abs=1e-12)

    # For a small spot step of 1, delta (~0.637) is the dominant term, residual is small (< 1e-3)
    assert delta_pnl == pytest.approx(0.63683, rel=1e-3)
    assert abs(residual) < 0.01


def test_stress_test_portfolio_handles_extreme_scocks_and_discloses_limitations():
    """Stress test evaluates portfolio value across multiple simultaneous parameter shocks."""
    c100 = make_call_contract(strike=100, days=180)
    positions = [(c100, 10)]  # Long 10 calls

    scenarios = [
        {"name": "Base", "spot_pct": 0.0, "vol_pct": 0.0, "rate_bps": 0, "time_days": 0},
        {"name": "Crash", "spot_pct": -0.20, "vol_pct": 0.50, "rate_bps": -50, "time_days": 1},
        {"name": "Rally", "spot_pct": 0.15, "vol_pct": -0.20, "rate_bps": 25, "time_days": 1},
    ]

    result = stress_test_portfolio(
        positions=positions,
        spot=100.0,
        volatility=0.25,
        rate=0.05,
        dividend=0.0,
        as_of=T0,
        scenarios=scenarios,
    )

    assert result["base_value"] > 0
    assert len(result["scenarios"]) == 3
    crash = next(s for s in result["scenarios"] if s["name"] == "Crash")
    assert crash["stressed_value"] < result["base_value"]  # For call, -20% spot crash dominates
    assert crash["pnl"] == crash["stressed_value"] - result["base_value"]
    assert result["evidence_class"] == "MATHEMATICAL_STRESS_SIMULATION"
