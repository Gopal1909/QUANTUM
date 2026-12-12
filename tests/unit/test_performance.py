import numpy as np
import pytest


def test_performance_metrics_use_initial_cash_and_separate_costs_and_unrealized():
    from quantum.analytics.performance import performance_report

    result = {
        "result_class": "SYNTHETIC_SIMULATION",
        "initial_cash": 1000,
        "initial_timestamp": "2023-12-31T15:30:00+05:30",
        "final_equity": 990,
        "gross_pnl": 0,
        "net_pnl": -10,
        "transaction_costs": 10,
        "realized_pnl": 0,
        "unrealized_pnl": 0,
        "slippage_cost": 2,
        "fills": [],
        "equity_curve": [
            {"timestamp": "2024-01-01T15:30:00+05:30", "equity": 1200, "gross_exposure": 200},
            {"timestamp": "2024-01-02T15:30:00+05:30", "equity": 900, "gross_exposure": 100},
            {"timestamp": "2024-01-03T15:30:00+05:30", "equity": 990, "gross_exposure": 0},
        ],
    }
    report = performance_report(result, periods_per_year=252)
    assert report["total_return"] == pytest.approx(-0.01)
    assert report["max_drawdown"] == pytest.approx(0.25)
    assert report["net_pnl"] == -10
    assert report["transaction_costs"] == 10
    assert report["result_class"] == "SYNTHETIC_SIMULATION"
    assert report["fill_count"] == 0
    assert "win_rate" not in report  # fills aren't round-trip trades
    assert report["annualized_metrics_warning"]


def test_flat_equity_has_undefined_sharpe_not_infinity():
    from quantum.analytics.performance import performance_report

    result = {
        "result_class": "SYNTHETIC_SIMULATION",
        "initial_cash": 1000,
        "initial_timestamp": "2023-12-31T15:30:00+05:30",
        "final_equity": 1000,
        "gross_pnl": 0,
        "net_pnl": 0,
        "transaction_costs": 0,
        "realized_pnl": 0,
        "unrealized_pnl": 0,
        "slippage_cost": 0,
        "fills": [],
        "equity_curve": [
            {"timestamp": "2024-01-01T15:30:00+05:30", "equity": 1000, "gross_exposure": 0},
            {"timestamp": "2024-01-02T15:30:00+05:30", "equity": 1000, "gross_exposure": 0},
        ],
    }
    report = performance_report(result)
    assert report["sharpe"] is None
    assert report["max_drawdown"] == 0


def test_seeded_bootstrap_is_deterministic_and_rejects_empty_samples():
    from quantum.analytics.performance import bootstrap_mean_interval

    sample = np.array([0.01, -0.02, 0.03, -0.01, 0.02])
    first = bootstrap_mean_interval(sample, seed=1, replications=200)
    assert first == bootstrap_mean_interval(sample, seed=1, replications=200)
    assert first["lower"] <= first["upper"]
    assert "IID" in first["assumption"]
    for bad in [[], [float("nan")], [float("inf")]]:
        with pytest.raises(ValueError):
            bootstrap_mean_interval(bad)
