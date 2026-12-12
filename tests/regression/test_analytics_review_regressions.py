import numpy as np
import pytest


def report_input():
    return {
        "result_class": "SYNTHETIC_SIMULATION",
        "initial_cash": 10000,
        "initial_timestamp": "2024-01-01T15:30:00+05:30",
        "final_equity": 10010,
        "gross_pnl": 10,
        "net_pnl": 10,
        "transaction_costs": 0,
        "realized_pnl": 0,
        "unrealized_pnl": 10,
        "slippage_cost": 0,
        "fills": [],
        "equity_curve": [
            {"timestamp": "2024-01-01T15:30:00+05:30", "equity": 10000, "gross_exposure": 0},
            {"timestamp": "2024-01-02T15:30:00+05:30", "equity": 10000, "gross_exposure": 1000},
            {"timestamp": "2024-01-03T15:30:00+05:30", "equity": 10010, "gross_exposure": 1010},
        ],
    }


def test_annualization_counts_actual_intervals_not_duplicate_initial_instant():
    from quantum.analytics.performance import performance_report

    sample = report_input()
    result = performance_report(sample)
    returns = np.array([0.0, 0.001])
    assert result["return_intervals"] == 2
    assert result["annualized_return"] == pytest.approx((10010 / 10000) ** (252 / 2) - 1)
    assert result["volatility"] == pytest.approx(returns.std(ddof=1) * np.sqrt(252))
    assert result["sharpe"] == pytest.approx(returns.mean() / returns.std(ddof=1) * np.sqrt(252))


def test_untimed_initial_cash_cannot_invent_an_annualization_interval():
    from quantum.analytics.performance import performance_report

    sample = report_input()
    del sample["initial_timestamp"]
    with pytest.raises(ValueError, match="initial_timestamp"):
        performance_report(sample)


def test_initial_same_time_discontinuous_nav_is_rejected():
    from quantum.analytics.performance import performance_report

    sample = report_input()
    sample["equity_curve"][0]["equity"] = 9000
    with pytest.raises(ValueError, match="initial|same"):
        performance_report(sample)


def test_explicitly_earlier_baseline_counts_one_additional_real_interval():
    from quantum.analytics.performance import performance_report

    sample = report_input()
    sample["initial_timestamp"] = "2023-12-31T15:30:00+05:30"
    result = performance_report(sample)
    assert result["return_intervals"] == 3
    assert result["annualized_return"] == pytest.approx((10010 / 10000) ** (252 / 3) - 1)


def test_one_instant_has_no_fabricated_return_or_annualized_statistics():
    from quantum.analytics.performance import performance_report

    sample = report_input()
    sample["equity_curve"] = sample["equity_curve"][:1]
    sample["final_equity"] = sample["initial_cash"]
    sample.update(gross_pnl=0, net_pnl=0, unrealized_pnl=0)
    result = performance_report(sample)
    assert result["return_intervals"] == 0
    assert result["total_return"] == 0
    for key in [
        "annualized_return",
        "sharpe",
        "sortino",
        "calmar",
        "var_95",
        "expected_shortfall_95",
    ]:
        assert result[key] is None


@pytest.mark.parametrize("scale", [1e160, 1e-200])
def test_inverse_volatility_refuses_overflow_or_degenerate_computed_weights(scale):
    from quantum.portfolio.allocation import allocate

    sample = np.array([[-1.0, -2.0], [1.0, 2.0], [-2.0, -1.0], [2.0, 1.0]]) * scale
    with pytest.raises(ValueError, match="finite|numer|stable|volatility"):
        allocate(sample, method="inverse_volatility", gross_limit=0.9, max_weight=0.6)
