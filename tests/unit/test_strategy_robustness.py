"""Unit tests for strategy evaluation, confidence intervals, and multiple-testing corrections."""

import math

from quantum.analytics.robustness import (
    calculate_sharpe_confidence_interval,
    evaluate_campaign_robustness,
)


def test_calculate_sharpe_confidence_interval_bounds():
    # 90 daily returns with mean=0.001 (0.1%), std=0.01 (1%)
    # Annualized Sharpe ~ 0.1 * sqrt(252) ~ 1.587
    daily_returns = [0.001] * 90
    # Add slight variation
    for i in range(len(daily_returns)):
        daily_returns[i] += 0.005 * ((-1) ** i)

    ci_low, ci_high = calculate_sharpe_confidence_interval(daily_returns, confidence=0.95)
    assert ci_low < ci_high
    # 95% CI should bracket the sample point estimate
    mean_r = sum(daily_returns) / len(daily_returns)
    var_r = sum((r - mean_r) ** 2 for r in daily_returns) / (len(daily_returns) - 1)
    std_r = math.sqrt(var_r)
    sample_sharpe = (mean_r / std_r) * math.sqrt(252)

    assert ci_low <= sample_sharpe <= ci_high


def test_evaluate_campaign_robustness_flags_drawdown_breach():
    campaign_summary = {
        "campaign_id": "CAMP:STAT_ARB:001",
        "strategy_id": "STAT_ARB_PAIR_01",
        "sessions_count": 90,
        "trading_sessions_count": 80,
        "no_trade_sessions_count": 10,
        "failed_sessions_count": 0,
        "total_trades": 120,
        "max_drawdown": 0.062,  # 6.2% breaches internal 5% limit
    }
    daily_returns = [0.0005] * 90

    report = evaluate_campaign_robustness(campaign_summary, daily_returns)
    assert report.is_90_sessions_reached is True
    assert report.passes_internal_5pct_drawdown is False
    assert report.verdict == "FAILED_DRAWDOWN_LIMIT"
