from quantum.research.microstructure.synthetic import generate_synthetic_lob_stream


def test_microstructure_runner_end_to_end_analysis():
    from quantum.research.microstructure.runner import analyze_microstructure_stream

    events = generate_synthetic_lob_stream(
        instrument="NSE:SYNTH_EQ",
        n_events=120,
        seed=101,
        initial_mid=1000.0,
        tick_size=0.05,
    )

    report = analyze_microstructure_stream(events)

    assert report["result_class"] == "SYNTHETIC_MICROSTRUCTURE_RESEARCH"
    assert "NOT real exchange market data" in report["limitation"]
    assert report["total_events"] == len(events)
    assert report["valid_book_snapshots"] > 50

    # Verify features and summary metrics exist
    summary = report["summary"]
    assert "average_spread" in summary
    assert "average_spread_bps" in summary
    assert "average_order_imbalance" in summary
    assert "total_ofi" in summary
    assert "trade_flow" in summary
    assert "realized_volatility" in summary
    assert "kyle_lambda" in summary
    assert "trade_count" in summary
    assert summary["trade_count"] > 0
    assert "average_effective_spread" in summary
    assert "average_realized_spread" in summary
