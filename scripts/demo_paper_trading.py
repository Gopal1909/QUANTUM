"""Milestone 6 Reproducible Demonstration: Real-Market-Data Paper Trading Infrastructure.

Demonstrates:
1. Streaming market data feed ingestion with timestamp and price causality.
2. Feed quality monitoring (sequence gaps, latency, staleness, crossed books).
3. Local event-driven PaperBroker execution with latency, slippage, and cost schedules.
4. Pre-trade RiskGate order checks and strategy suspension on feed degradation.
5. Independent reconciliation engine auditing order lifecycle, cash, positions, and fees.
6. Market event recording with SHA-256 stream integrity hash.
"""

import sys
from pathlib import Path

from quantum.paper.demo import run_paper_demo


def main() -> int:
    output_dir = Path("artifacts/paper-demo")
    print("=" * 70)
    print("QUANTUM PLATFORM — PHASE 6: REAL-MARKET-DATA PAPER TRADING DEMO")
    print("=" * 70)
    print("Executing event-driven paper trading simulation...")

    report = run_paper_demo(output_dir=output_dir, steps=40, seed=42)

    print("\n1. Paper Portfolio Capital & NAV:")
    print(f"   Initial Cash:        Rs {report['initial_cash']:,.2f}")
    print(f"   Current Cash:        Rs {report['cash']:,.2f}")
    print(f"   Current NAV:         Rs {report['nav']:,.2f}")
    print(f"   Realized Gross P&L:  Rs {report['realized_pnl']:,.2f}")
    print(f"   Total Fees Paid:     Rs {report['total_fees']:,.2f}")

    print("\n2. Holdings & Open Orders:")
    for inst, qty in report["positions"].items():
        print(f"   - {inst:<20} Quantity: {qty:>5} shares")
    print(f"   Open Orders:         {report['open_orders_count']}")
    print(f"   Orders Processed:    {report['orders_count']}")
    print(f"   Simulated Fills:     {report['fills_count']}")

    print("\n3. Feed Health & Risk State:")
    print(f"   Feed Healthy:        {report['feed_healthy']}")
    print(f"   Strategy Suspended:  {report['strategy_suspended']}")
    if report["suspension_reason"]:
        print(f"   Suspension Reason:   {report['suspension_reason']}")

    print("\n4. Independent Audit & Reconciliation:")
    print(f"   Reconciliation Pass: {report['is_reconciled']}")
    print(f"   Discrepancies:       {report['discrepancy_count']}")
    print(f"   Event Tape Hash:     {report['recorder_hash'][:16]}...")

    print("\n" + "=" * 70)
    print(f"Summary artifact saved to: {output_dir / 'paper_demo_summary.json'}")
    print(f"Event audit tape saved to: {output_dir / 'paper_events.jsonl'}")
    print("DISCLAIMER: All orders executed in local paper broker. Live execution is UNAVAILABLE.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
