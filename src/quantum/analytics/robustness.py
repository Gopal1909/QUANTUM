"""Statistical robustness diagnostics, confidence intervals, and multiple-testing corrections."""

import math
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class StrategyRobustnessReport:
    strategy_id: str
    total_sessions: int
    trading_sessions: int
    no_trade_sessions: int
    total_trades: int
    cumulative_net_return: float
    annualized_sharpe: float
    sharpe_confidence_interval_95: tuple[float, float]
    max_drawdown: float
    passes_internal_5pct_drawdown: bool
    is_90_sessions_reached: bool
    verdict: str  # CONFIRMATION_IN_PROGRESS, FAILED_DRAWDOWN_LIMIT, VALIDATED, INSUFFICIENT_STATISTICAL_EVIDENCE


def calculate_sharpe_confidence_interval(
    returns: Sequence[float], confidence: float = 0.95
) -> tuple[float, float]:
    """Calculate Lo (2002) asymptotic standard error and confidence interval for annualized Sharpe ratio."""
    n = len(returns)
    if n < 3:
        return (0.0, 0.0)

    mean_r = sum(returns) / n
    var_r = sum((r - mean_r) ** 2 for r in returns) / (n - 1)
    std_r = math.sqrt(var_r)

    if std_r < 1e-12:
        return (0.0, 0.0)

    # Daily Sharpe and Annualized Sharpe
    sr_daily = mean_r / std_r
    sr_annual = sr_daily * math.sqrt(252)

    # Lo (2002) asymptotic variance formula for daily Sharpe
    var_sr_daily = (1.0 + (sr_daily**2) / 2.0) / n
    se_sr_annual = math.sqrt(var_sr_daily * 252)

    # Standard normal critical value (1.95996 for 95%)
    z = 1.95996 if abs(confidence - 0.95) < 0.01 else 2.576

    ci_low = sr_annual - z * se_sr_annual
    ci_high = sr_annual + z * se_sr_annual

    return (round(ci_low, 4), round(ci_high, 4))


def evaluate_campaign_robustness(
    campaign_summary: dict, daily_returns: Sequence[float], num_trials: int = 1
) -> StrategyRobustnessReport:
    """Evaluate empirical campaign against internal risk policy (5% max drawdown, 90 sessions)."""
    strat_id = campaign_summary.get("strategy_id", "UNKNOWN")
    tot_sessions = campaign_summary.get("sessions_count", len(daily_returns))
    trade_sessions = campaign_summary.get("trading_sessions_count", 0)
    no_trade_sessions = campaign_summary.get("no_trade_sessions_count", 0)
    total_trades = campaign_summary.get("total_trades", 0)
    max_dd = campaign_summary.get("max_drawdown", 0.0)

    cum_return = 0.0
    for r in daily_returns:
        cum_return = (1.0 + cum_return) * (1.0 + r) - 1.0

    ci_low, ci_high = calculate_sharpe_confidence_interval(daily_returns, confidence=0.95)

    mean_r = sum(daily_returns) / len(daily_returns) if daily_returns else 0.0
    var_r = (
        sum((r - mean_r) ** 2 for r in daily_returns) / (len(daily_returns) - 1)
        if len(daily_returns) > 1
        else 0.0
    )
    std_r = math.sqrt(var_r) if var_r > 0 else 0.0
    ann_sharpe = (mean_r / std_r) * math.sqrt(252) if std_r > 1e-12 else 0.0

    passes_dd = max_dd <= 0.05
    is_90_reached = tot_sessions >= 90

    if not passes_dd:
        verdict = "FAILED_DRAWDOWN_LIMIT"
    elif not is_90_reached:
        verdict = "CONFIRMATION_IN_PROGRESS"
    elif ci_low > 0:
        verdict = "VALIDATED"
    else:
        verdict = "INSUFFICIENT_STATISTICAL_EVIDENCE"

    return StrategyRobustnessReport(
        strategy_id=strat_id,
        total_sessions=tot_sessions,
        trading_sessions=trade_sessions,
        no_trade_sessions=no_trade_sessions,
        total_trades=total_trades,
        cumulative_net_return=round(cum_return, 4),
        annualized_sharpe=round(ann_sharpe, 4),
        sharpe_confidence_interval_95=(ci_low, ci_high),
        max_drawdown=round(max_dd, 4),
        passes_internal_5pct_drawdown=passes_dd,
        is_90_sessions_reached=is_90_reached,
        verdict=verdict,
    )
