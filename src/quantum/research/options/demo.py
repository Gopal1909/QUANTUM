"""Comprehensive reproducible demonstration of options research capabilities.

Covers BSM/CRR pricing convergence, Greeks, implied volatility surface,
historical volatility estimators, causal regimes, delayed delta hedging,
and portfolio stress testing. All data and fills are explicitly SYNTHETIC.
Live execution is structurally UNAVAILABLE.
"""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

from quantum.data.models import Provenance
from quantum.research.options.attribution import (
    greek_pnl_attribution,
    stress_test_portfolio,
)
from quantum.research.options.binomial import binomial_price
from quantum.research.options.greeks import analytic_greeks
from quantum.research.options.hedging import (
    SyntheticHedgeObservation,
    run_delta_hedge,
)
from quantum.research.options.historical_volatility import historical_volatility
from quantum.research.options.implied_volatility import implied_volatility
from quantum.research.options.models import OptionContract, OptionObservation
from quantum.research.options.pricing import bsm_price
from quantum.research.options.regimes import volatility_regimes
from quantum.research.options.surface import build_surface


def run_options_demo(output_dir: Path, seed: int = 42) -> dict:
    """Execute end-to-end options research demonstration and save artifacts."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    base_time = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)

    # 1. Theoretical Pricing & Numerical Convergence (BSM vs CRR)
    spot = 100.0
    strike = 100.0
    time_yr = 0.5
    rate = 0.05
    vol = 0.25
    dividend = 0.0

    bsm_call = bsm_price(spot, strike, time_yr, rate, vol, "CALL", dividend)
    crr_100 = binomial_price(spot, strike, time_yr, rate, vol, "CALL", dividend, steps=100)
    crr_500 = binomial_price(spot, strike, time_yr, rate, vol, "CALL", dividend, steps=500)
    greeks = analytic_greeks(spot, strike, time_yr, rate, vol, "CALL", dividend)

    pricing_summary = {
        "bsm_price": bsm_call,
        "crr_100_steps": crr_100,
        "crr_500_steps": crr_500,
        "crr_bsm_abs_error_500": abs(crr_500 - bsm_call),
        "greeks": greeks,
    }

    # 2. Implied Volatility Inversion
    iv_result = implied_volatility(bsm_call, spot, strike, time_yr, rate, "CALL", dividend)

    # 3. Volatility Surface Construction
    prov = Provenance(
        source="synthetic_options_demo",
        license="research_only",
        retrieved_at=base_time,
        synthetic=True,
    )

    quotes = []
    strikes = [90.0, 95.0, 100.0, 105.0, 110.0]
    expiries = [30, 90]

    for days in expiries:
        exp_dt = base_time + timedelta(days=days)
        t_exp = days / 365.0
        for k in strikes:
            # skew: lower strike higher vol
            skew_vol = 0.25 - 0.05 * (k - 100.0) / 100.0
            prem = bsm_price(spot, k, t_exp, rate, skew_vol, "CALL", dividend)
            tick = Decimal("0.05")
            bid_units = round(Decimal(str(round(prem * 0.99, 4))) / tick)
            ask_units = max(bid_units + 1, round(Decimal(str(round(prem * 1.01, 4))) / tick))
            bid_px = (bid_units * tick).quantize(tick)
            ask_px = (ask_units * tick).quantize(tick)
            c = OptionContract(
                contract_id=f"DEMO:CALL_{int(k)}_{days}D",
                underlying="DEMO:NIFTY",
                option_type="CALL",
                strike=Decimal(str(k)),
                expiry=exp_dt,
                exercise_style="EUROPEAN",
                settlement="CASH",
                multiplier=Decimal("1"),
                lot_size=1,
                tick_size=tick,
                currency="INR",
            )
            obs = OptionObservation(
                contract=c,
                spot=Decimal(str(spot)),
                bid=bid_px,
                ask=ask_px,
                implied_volatility=skew_vol,
                volume=100,
                open_interest=500,
                exchange_timestamp=base_time,
                receive_timestamp=base_time,
                provenance=prov,
            )
            quotes.append(obs)

    surface = build_surface(
        quotes, as_of=base_time, rate=rate, dividend=dividend, max_age_seconds=60.0
    )
    surface_sample_iv = surface.volatility(100.0, 60.0 / 365.0)

    # 4. Historical Volatility & Regimes
    # Simulate 100 days of underlying prices via GBM
    n_days = 100
    dt = 1.0 / 252.0
    returns = rng.normal((rate - 0.5 * (vol**2)) * dt, vol * np.sqrt(dt), size=n_days)
    price_path = spot * np.exp(np.cumsum(np.insert(returns, 0, 0.0)))

    dates = pd.date_range(
        base_time - timedelta(days=n_days), periods=n_days + 1, freq="D", tz="UTC"
    )
    df_prices = pd.DataFrame(
        {
            "timestamp": dates,
            "available_at": dates,
            "open": price_path * 0.995,
            "high": price_path * 1.01,
            "low": price_path * 0.99,
            "close": price_path,
        }
    )

    hvol_series = historical_volatility(
        df_prices,
        window=20,
        periods_per_year=252,
        method="close",
        as_of=dates[-1],
    )
    regimes = volatility_regimes(hvol_series, lookback=30, min_periods=10)

    # 5. Delayed Delta Hedging Simulator
    put_contract = OptionContract(
        contract_id="DEMO:PUT_100_90D",
        underlying="DEMO:NIFTY",
        option_type="PUT",
        strike=Decimal("100"),
        expiry=base_time + timedelta(days=90),
        exercise_style="EUROPEAN",
        settlement="CASH",
        multiplier=Decimal("10"),
        lot_size=1,
        tick_size=Decimal("0.05"),
        currency="INR",
    )

    # Create 10 hedge steps
    hedge_obs = []
    sim_spot = 100.0
    for i in range(10):
        t_event = base_time + timedelta(minutes=i * 15)
        t_recv = t_event + timedelta(seconds=2)
        sim_spot += float(rng.normal(0, 0.5))
        sim_spot = max(10.0, sim_spot)
        hedge_obs.append(
            SyntheticHedgeObservation(
                event_ts=t_event,
                received_ts=t_recv,
                spot=Decimal(f"{sim_spot:.2f}"),
                annual_volatility=vol,
                source="demo_stream",
                synthetic=True,
            )
        )

    hedge_report = run_delta_hedge(
        contract=put_contract,
        observations=hedge_obs,
        initial_cash=Decimal("20000"),
        option_quantity=1,
        initial_premium=Decimal("6.50"),
        rate=rate,
        dividend=dividend,
        execution_delay_seconds=5.0,
        fee_bps=Decimal("5"),
        underlying_limit=50,
        max_loss=Decimal("1000"),
    )

    # 6. Stress Testing & Attribution
    stress_scenarios = [
        {"name": "Base", "spot_pct": 0.0, "vol_pct": 0.0},
        {"name": "Market Crash -15%", "spot_pct": -0.15, "vol_pct": 0.40},
        {"name": "Market Rally +10%", "spot_pct": 0.10, "vol_pct": -0.15},
    ]
    stress_results = stress_test_portfolio(
        positions=[(put_contract, 2)],
        spot=spot,
        volatility=vol,
        rate=rate,
        as_of=base_time,
        scenarios=stress_scenarios,
    )

    attr_results = greek_pnl_attribution(
        spot_start=100.0,
        spot_end=98.0,
        vol_start=0.25,
        vol_end=0.26,
        rate_start=rate,
        rate_end=rate,
        time_start=0.5,
        time_end=0.49,
        strike=100.0,
        option_type="PUT",
    )

    final_report = {
        "title": "QUANTUM Institutional Options Research Demonstration",
        "seed": seed,
        "synthetic": True,
        "evidence_class": "SYNTHETIC_RESEARCH_DEMONSTRATION",
        "live_execution": "UNAVAILABLE",
        "pricing_convergence": pricing_summary,
        "iv_inversion": {
            "recovered_volatility": iv_result["volatility"],
            "converged": iv_result["converged"],
            "iterations": iv_result["iterations"],
        },
        "volatility_surface": {
            "knot_count": len(surface.points),
            "sample_query_strike_100_t60d": surface_sample_iv,
            "surface_diagnostics": surface.diagnostics(),
        },
        "historical_volatility": {
            "latest_close_vol": float(hvol_series.dropna().iloc[-1]),
            "latest_regime": str(regimes["regime"].iloc[-1]),
        },
        "hedging_simulation": {
            "initial_cash": float(hedge_report.initial_cash),
            "final_cash": float(hedge_report.cash),
            "nav": float(hedge_report.nav),
            "realized_gross": float(hedge_report.realized_gross),
            "unrealized_gross": float(hedge_report.unrealized_gross),
            "total_fees": float(hedge_report.total_fees),
            "fills_count": len(hedge_report.fills),
            "decisions_count": len(hedge_report.decisions),
            "halted": hedge_report.halted,
        },
        "stress_testing": stress_results,
        "greek_attribution": attr_results,
        "limitations": [
            "All pricing, quotes, fills, and cash values are synthetic demonstrations.",
            "No market edge, real liquidity, or actual trading profitability is asserted.",
            "Live execution is structurally unavailable.",
        ],
    }

    # Persist summary JSON
    summary_file = output_dir / "options_demo_summary.json"
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump(final_report, f, indent=2, default=str)

    return final_report
