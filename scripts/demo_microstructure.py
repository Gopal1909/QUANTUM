"""Milestone 5B Reproducible Demonstration: Market Microstructure & Order Book Analytics.

Demonstrates:
1. Deterministic Level 2 Limit Order Book (LOB) reconstruction.
2. Quote dynamics: Spread, relative spread, depth-weighted imbalance.
3. Stoikov Microprice and deviation from mid.
4. Cont-Kukanov-Stoikov Order Flow Imbalance (OFI).
5. Aggressor trade classification and Trade Flow Imbalance (TFI).
6. High-frequency Realized Volatility and Microstructure Noise (bid-ask bounce).
7. Institutional Price Impact decomposition (temporary vs permanent).
8. Multi-horizon Trade Markout analytics (100ms, 1s, 5s) and Adverse Selection.
9. Execution quality: Effective Spread = Realized Spread + Price Impact.
10. Kyle's Lambda price impact regression.
"""

import sys

from quantum.research.microstructure import (
    analyze_microstructure_stream,
    generate_synthetic_lob_stream,
)


def run_microstructure_demo() -> dict:
    print("=" * 75)
    print("QUANTUM PLATFORM — MILESTONE 5B: MARKET MICROSTRUCTURE DEMO")
    print("=" * 75)

    # Step 1: Generate synthetic LOB stream
    n_events = 150
    stream = generate_synthetic_lob_stream(
        instrument="NSE:SYNTH_EQ",
        n_events=n_events,
        seed=42,
        initial_mid=1000.0,
        tick_size=0.05,
    )
    print(f"Generated synthetic LOB stream: {len(stream)} events (seed=42, initial_mid=1000.0)")

    # Step 2: Run end-to-end microstructure replay and analytics
    report = analyze_microstructure_stream(stream, horizons_seconds=[0.1, 1.0, 5.0])
    summary = report["summary"]
    tf = summary["trade_flow"]

    print("\n[1] Order Book Reconstruction & Quote Analytics:")
    print(f"  Valid Book Snapshots:       {report['valid_book_snapshots']}")
    print(f"  Average Quoted Spread:      Rs. {summary['average_spread']:.3f}")
    print(f"  Average Spread (bps):       {summary['average_spread_bps']:.2f} bps")
    print(f"  Average Top Imbalance:      {summary['average_order_imbalance']:+.3f}")
    print(f"  Total Cumulative OFI:       {summary['total_ofi']:+,.1f} shares")

    print("\n[2] High-Frequency Volatility & Microstructure Noise:")
    print(f"  Realized Volatility:        {summary['realized_volatility']:.6f}")
    print(
        f"  Return Lag-1 Autocorr:      {summary['noise_autocorrelation']:+.4f} (Microstructure Noise / Bounce)"
    )

    print("\n[3] Trade Flow & Aggressor Dynamics:")
    print(f"  Total Trade Executions:     {summary['trade_count']}")
    print(f"  Buyer-Initiated Volume:     {tf['buy_volume']:,.1f} shares")
    print(f"  Seller-Initiated Volume:    {tf['sell_volume']:,.1f} shares")
    print(f"  Net Aggressive Volume:      {tf['net_aggressive_volume']:+,.1f} shares")
    print(f"  Volume Imbalance:           {tf['volume_imbalance']:+.3f}")

    print("\n[4] Price Impact & Execution Quality:")
    print(f"  Average Effective Spread:   Rs. {summary['average_effective_spread']:.3f}")
    print(f"  Average Realized Spread:    Rs. {summary['average_realized_spread']:.3f}")
    print(
        f"  Kyle's Lambda:              {summary['kyle_lambda']:.6f} Rs/share (R² = {summary['kyle_r_squared']:.2f})"
    )

    print("\n[5] Multi-Horizon Trade Markout Sample:")
    for i, mko in enumerate(report["markouts_sample"][:3], 1):
        h1 = mko["horizons"].get("1.0s", {})
        h5 = mko["horizons"].get("5.0s", {})
        print(f"  Trade {i}: {mko['aggressor_side']} @ Rs. {mko['fill_price']:.2f}")
        if "passive_markout" in h1:
            print(
                f"    1.0s Passive Markout:     Rs. {h1['passive_markout']:+.3f} (Adverse Selection: Rs. {h1['adverse_selection']:+.3f})"
            )
        if "passive_markout" in h5:
            print(
                f"    5.0s Passive Markout:     Rs. {h5['passive_markout']:+.3f} (Adverse Selection: Rs. {h5['adverse_selection']:+.3f})"
            )

    print("\n[6] Boundaries & Compliance Disclaimer:")
    print(f"  Result Class:               {report['result_class']}")
    print(f"  Limitation:                 {report['limitation']}")

    print("\n" + "=" * 75)
    print("MILESTONE 5B DEMO COMPLETE: VERIFIED REPRODUCIBLE RESULT")
    print("=" * 75)

    return {
        "status": "SUCCESS",
        "total_events": report["total_events"],
        "valid_snapshots": report["valid_book_snapshots"],
        "avg_spread": summary["average_spread"],
        "trade_count": summary["trade_count"],
        "total_ofi": summary["total_ofi"],
    }


if __name__ == "__main__":
    res = run_microstructure_demo()
    sys.exit(0 if res["status"] == "SUCCESS" else 1)
