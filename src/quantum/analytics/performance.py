"""Descriptive hypothetical NAV metrics; no inference of executable trading edge."""

import math

import numpy as np
import pandas as pd


def bootstrap_mean_interval(returns, seed: int = 42, replications: int = 1000) -> dict:
    values = np.asarray(returns, dtype=float)
    if values.ndim != 1 or len(values) < 2 or not np.isfinite(values).all():
        raise ValueError("At least two finite one-dimensional returns required")
    if (
        type(seed) is not int
        or seed < 0
        or type(replications) is not int
        or not 100 <= replications <= 100000
    ):
        raise ValueError("Nonnegative seed and 100..100000 replications required")
    rng = np.random.default_rng(seed)
    means = np.array(
        [rng.choice(values, size=len(values), replace=True).mean() for _ in range(replications)]
    )
    lower, upper = np.quantile(means, [0.025, 0.975])
    return {
        "mean": float(values.mean()),
        "lower": float(lower),
        "upper": float(upper),
        "seed": seed,
        "replications": replications,
        "assumption": "IID observation bootstrap; ignores autocorrelation, regime changes and selection bias",
    }


def performance_report(result: dict, periods_per_year: int = 252) -> dict:
    if type(periods_per_year) is not int or periods_per_year < 1:
        raise ValueError("periods_per_year must be an explicit positive integer")
    curve = result["equity_curve"]
    if not curve:
        raise ValueError("Equity curve cannot be empty")
    dates = pd.DatetimeIndex([pd.Timestamp(item["timestamp"]) for item in curve])
    if (
        dates.tz is None
        or dates.hasnans
        or dates.has_duplicates
        or not dates.is_monotonic_increasing
    ):
        raise ValueError("Equity observations require unique ordered aware dates")
    if "initial_timestamp" not in result:
        raise ValueError("Explicit initial_timestamp is required; no untimed return interval")
    initial_time = pd.Timestamp(result["initial_timestamp"])
    if pd.isna(initial_time) or initial_time.tzinfo is None or initial_time > dates[0]:
        raise ValueError("initial_timestamp must be aware and no later than the first NAV")
    initial_cash = float(result["initial_cash"])
    if not math.isfinite(initial_cash) or initial_cash <= 0:
        raise ValueError("Initial cash must be finite and positive")
    nav = np.array([row["equity"] for row in curve], dtype=float)
    if initial_time == dates[0]:
        if nav[0] != initial_cash:
            raise ValueError(
                "NAV at initial_timestamp must equal initial cash; same-time discontinuity"
            )
    else:
        nav = np.insert(nav, 0, initial_cash)
    if not np.isfinite(nav).all() or (nav <= 0).any():
        raise ValueError("NAV must be finite and strictly positive")
    returns = nav[1:] / nav[:-1] - 1
    intervals = len(returns)
    peaks = np.maximum.accumulate(nav)
    drawdown = 1 - nav / peaks
    std = float(returns.std(ddof=1)) if intervals > 1 else 0
    downside = float(np.sqrt(np.mean(np.minimum(returns, 0) ** 2))) if intervals else 0
    total = float(nav[-1] / initial_cash - 1)
    annual_log = (
        math.log(nav[-1] / initial_cash) * periods_per_year / intervals if intervals else None
    )
    annual = math.expm1(annual_log) if annual_log is not None and abs(annual_log) < 700 else None
    negative = -returns
    var = float(np.quantile(negative, 0.95)) if intervals else None
    tail = negative[negative >= var] if intervals else np.array([])
    exposures = np.array([row["gross_exposure"] / row["equity"] for row in curve], dtype=float)
    if not np.isfinite(exposures).all():
        raise ValueError("Exposure must be finite")
    turnover = sum(abs(fill["quantity"] * fill["price"]) for fill in result["fills"]) / float(
        result["initial_cash"]
    )
    report = {
        key: result[key]
        for key in (
            "result_class",
            "gross_pnl",
            "net_pnl",
            "transaction_costs",
            "realized_pnl",
            "unrealized_pnl",
            "slippage_cost",
        )
    }
    report.update(
        {
            "total_return": total,
            "annualized_return": annual,
            "sharpe": float(returns.mean() / std * math.sqrt(periods_per_year))
            if std > 0
            else None,
            "sortino": float(returns.mean() / downside * math.sqrt(periods_per_year))
            if downside > 0
            else None,
            "volatility": std * math.sqrt(periods_per_year),
            "max_drawdown": float(drawdown.max()),
            "average_drawdown": float(drawdown.mean()),
            "calmar": annual / float(drawdown.max())
            if annual is not None and drawdown.max() > 0
            else None,
            "var_95": max(0, var) if var is not None else None,
            "expected_shortfall_95": max(0, float(tail.mean())) if intervals else None,
            "average_gross_exposure": float(exposures.mean()),
            "turnover": turnover,
            "fill_count": len(result["fills"]),
            "periods_per_year": periods_per_year,
            "return_intervals": intervals,
            "initial_timestamp": initial_time.isoformat(),
            "risk_free_rate": 0,
            "annualized_metrics_warning": "Observation-frequency annualization with zero risk-free rate; short/intraday samples and synthetic paths are not evidence of future performance",
            "trade_statistics_status": "NOT_COMPUTED_NO_ROUND_TRIP_TRADE_MATCHER",
        }
    )
    return report
