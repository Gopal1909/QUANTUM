"""Greek P&L attribution and scenario stress testing for options portfolios.

This is a mathematical revaluation and sensitivity decomposition module.
Attribution decomposes price changes into first- and second-order Greek
contributions and an explicit higher-order residual.
Stress testing applies instantaneous and multi-parameter shifts across
underlying spot, volatility, interest rate, and time decay.
These theoretical models are not executable quotes or live margin certifications.
"""

from datetime import datetime

from quantum.research.options.greeks import analytic_greeks
from quantum.research.options.models import OptionContract
from quantum.research.options.pricing import _finite, _kind, _number, bsm_price


def greek_pnl_attribution(
    spot_start: float,
    spot_end: float,
    vol_start: float,
    vol_end: float,
    rate_start: float,
    rate_end: float,
    time_start: float,
    time_end: float,
    strike: float,
    option_type: str = "CALL",
    dividend: float = 0.0,
) -> dict[str, object]:
    """Decompose European option price change into Greek components and residual."""
    s0 = _number(spot_start, "spot_start")
    s1 = _number(spot_end, "spot_end")
    v0 = _number(vol_start, "vol_start")
    v1 = _number(vol_end, "vol_end")
    r0 = _number(rate_start, "rate_start")
    r1 = _number(rate_end, "rate_end")
    t0 = _number(time_start, "time_start")
    t1 = _number(time_end, "time_end")
    k = _number(strike, "strike")
    q = _number(dividend, "dividend")
    kind = _kind(option_type)

    if s0 <= 0 or s1 <= 0 or k <= 0 or v0 <= 0 or v1 <= 0:
        raise ValueError("spot, strike, and volatility must be strictly positive")
    if t0 <= 0 or t1 < 0 or t1 > t0:
        raise ValueError(
            "time_start must be positive and time_end must be non-negative and <= time_start"
        )

    price_start = bsm_price(s0, k, t0, r0, v0, kind, q)
    price_end = bsm_price(s1, k, t1, r1, v1, kind, q)
    actual_change = _finite(price_end - price_start)

    greeks = analytic_greeks(s0, k, t0, r0, v0, kind, q)

    ds = s1 - s0
    dvol = v1 - v0
    drate = r1 - r0
    dt_elapsed = t0 - t1  # positive for elapsed time

    delta_pnl = _finite(greeks["delta"] * ds)
    gamma_pnl = _finite(0.5 * greeks["gamma"] * (ds**2))
    theta_pnl = _finite(greeks["theta"] * dt_elapsed)
    vega_pnl = _finite(greeks["vega"] * dvol)
    rho_pnl = _finite(greeks["rho"] * drate)

    attributed = delta_pnl + gamma_pnl + theta_pnl + vega_pnl + rho_pnl
    residual = _finite(actual_change - attributed)

    return {
        "price_start": price_start,
        "price_end": price_end,
        "actual_change": actual_change,
        "delta_pnl": delta_pnl,
        "gamma_pnl": gamma_pnl,
        "theta_pnl": theta_pnl,
        "vega_pnl": vega_pnl,
        "rho_pnl": rho_pnl,
        "residual": residual,
        "unexplained_pct": (abs(residual) / abs(actual_change) * 100.0)
        if actual_change != 0
        else 0.0,
        "model": "EUROPEAN_BSM_TAYLOR_EXPANSION",
        "evidence_class": "MATHEMATICAL_MODEL",
    }


def stress_test_portfolio(
    positions: list[tuple[OptionContract, int]],
    spot: float,
    volatility: float,
    rate: float,
    as_of: datetime,
    scenarios: list[dict],
    dividend: float = 0.0,
) -> dict:
    """Stress test a portfolio of European options across multi-parameter scenarios."""
    spot = _number(spot, "spot")
    volatility = _number(volatility, "volatility")
    rate = _number(rate, "rate")
    dividend = _number(dividend, "dividend")

    if not isinstance(positions, list) or not positions:
        raise ValueError("positions must be a non-empty list of (OptionContract, quantity) tuples")
    if spot <= 0 or volatility <= 0:
        raise ValueError("spot and volatility must be strictly positive")

    def value_portfolio(s: float, vol: float, r: float, time_shift_years: float) -> float:
        total = 0.0
        for contract, quantity in positions:
            if not isinstance(contract, OptionContract):
                raise ValueError("contract must be an OptionContract")
            if not isinstance(quantity, int):
                raise ValueError("quantity must be an integer")
            if contract.exercise_style != "EUROPEAN":
                raise ValueError("only EUROPEAN exercise style is supported for stress testing")

            t_remaining = max(0.0, contract.time_to_expiry(as_of) - time_shift_years)
            px = bsm_price(
                s,
                float(contract.strike),
                t_remaining,
                r,
                vol,
                contract.option_type,
                dividend,
            )
            multiplier = float(contract.multiplier)
            total += px * quantity * multiplier
        return total

    base_value = value_portfolio(spot, volatility, rate, 0.0)

    scenario_results = []
    for sc in scenarios:
        name = sc.get("name", "Unnamed")
        spot_pct = float(sc.get("spot_pct", 0.0))
        vol_pct = float(sc.get("vol_pct", 0.0))
        rate_bps = float(sc.get("rate_bps", 0.0))
        time_days = float(sc.get("time_days", 0.0))

        stressed_spot = max(0.001, spot * (1.0 + spot_pct))
        stressed_vol = max(0.001, volatility * (1.0 + vol_pct))
        stressed_rate = rate + (rate_bps / 10000.0)
        time_shift = time_days / 365.0

        stressed_val = value_portfolio(stressed_spot, stressed_vol, stressed_rate, time_shift)
        pnl = stressed_val - base_value
        pnl_pct = (pnl / base_value * 100.0) if base_value != 0 else 0.0

        scenario_results.append(
            {
                "name": name,
                "spot_pct": spot_pct,
                "vol_pct": vol_pct,
                "rate_bps": rate_bps,
                "time_days": time_days,
                "stressed_spot": stressed_spot,
                "stressed_vol": stressed_vol,
                "stressed_rate": stressed_rate,
                "stressed_value": stressed_val,
                "pnl": pnl,
                "pnl_pct": pnl_pct,
            }
        )

    return {
        "as_of": as_of.isoformat(),
        "spot": spot,
        "volatility": volatility,
        "rate": rate,
        "dividend": dividend,
        "base_value": base_value,
        "position_count": len(positions),
        "scenarios": scenario_results,
        "model": "EUROPEAN_BSM_FULL_REVALUATION",
        "evidence_class": "MATHEMATICAL_STRESS_SIMULATION",
        "limitation": "Instantaneous or uniform shock revaluation; does not model liquidity, slippage, or skew deformation.",
    }
