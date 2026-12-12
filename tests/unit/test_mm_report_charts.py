from quantum.strategies.market_making.reporting import render_html


def test_report_charts_spread_capture_and_adverse_selection_outcomes():
    report = {
        "comparison": [
            {
                "policy": "fixed",
                "parameters": {"initial_cash": "1000"},
                "pnl": {"net_pnl": "1", "gross_spread_capture": "2"},
                "metrics": {"max_drawdown": "0"},
                "curve": [{"inventory": 1, "equity": "1001", "drawdown": "0"}],
                "fills": [
                    {
                        "kind": "MAKER",
                        "side": "BUY",
                        "price": "99",
                        "reference_mid": "100",
                        "quantity": 1,
                    }
                ],
                "markouts": [{"horizons": {"1.0s": {"adverse_selection": 0.5}}}],
            }
        ]
    }
    html = render_html(report)
    assert "Cumulative maker fill-to-mid capture" in html
    assert "Adverse selection (1 second" in html
    assert html.count("<svg") >= 5
