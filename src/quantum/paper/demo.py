"""Reproducible demonstration of real-market-data paper trading infrastructure."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from quantum.execution.costs import CostSchedule
from quantum.execution.models import Order, OrderType, Side
from quantum.paper.engine import PaperTradingEngine
from quantum.paper.feed.mock import MockStreamingProvider
from quantum.risk.engine import RiskLimits


def run_paper_demo(
    output_dir: Path,
    steps: int = 40,
    seed: int = 42,
) -> dict:
    """Execute paper trading simulation with streaming quotes, risk gating, and reconciliation."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    tape_path = output_dir / "paper_events.jsonl"

    cost_schedule = CostSchedule(
        version="v1_paper_demo",
        effective_from=datetime(2025, 1, 1).date(),
        effective_to=datetime(2030, 1, 1).date(),
        source="synthetic_paper_costs",
        synthetic=True,
        brokerage_bps=Decimal("5"),
        exchange_bps=Decimal("3"),
        gst_rate=Decimal("0.18"),
    )

    risk_limits = RiskLimits(
        max_order_quantity=500,
        max_order_notional=500000.0,
        max_position_weight=0.5,
        max_gross_exposure=0.9,
    )

    engine = PaperTradingEngine(
        initial_cash=Decimal("500000"),
        cost_schedule=cost_schedule,
        risk_limits=risk_limits,
        recorder_path=tape_path,
        execution_latency_ms=10,
        max_stale_seconds=5.0,
    )

    t0 = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)
    p_reliance = MockStreamingProvider(
        instrument="NSE:RELIANCE",
        base_price=Decimal("2500.00"),
        tick_size=Decimal("0.05"),
        start_time=t0,
        seed=seed,
    )
    p_tcs = MockStreamingProvider(
        instrument="NSE:TCS",
        base_price=Decimal("3500.00"),
        tick_size=Decimal("0.05"),
        start_time=t0,
        seed=seed + 1,
    )

    order_seq = 0
    with engine:
        for step in range(steps):
            q_rel = p_reliance.generate_next_event()
            q_tcs = p_tcs.generate_next_event()

            engine.process_event(q_rel)
            engine.process_event(q_tcs)

            # Automated strategy orders
            # Buy order on RELIANCE at step 2, 8, 14
            if step in (2, 8, 14):
                order_seq += 1
                buy_order = Order(
                    order_id=f"STRAT:BUY:{order_seq:04d}",
                    strategy="PAPER_MOMENTUM",
                    instrument="NSE:RELIANCE",
                    side=Side.BUY,
                    quantity=20,
                    submitted_at=q_rel.received_ts,
                    order_type=OrderType.MARKET,
                )
                engine.submit_order(buy_order)

            # Buy order on TCS at step 4, 10
            if step in (4, 10):
                order_seq += 1
                buy_order = Order(
                    order_id=f"STRAT:BUY:{order_seq:04d}",
                    strategy="PAPER_MOMENTUM",
                    instrument="NSE:TCS",
                    side=Side.BUY,
                    quantity=15,
                    submitted_at=q_tcs.received_ts,
                    order_type=OrderType.MARKET,
                )
                engine.submit_order(buy_order)

            # Partial profit-taking sell on RELIANCE at step 20
            if step == 20 and engine.broker.get_position("NSE:RELIANCE") >= 10:
                order_seq += 1
                sell_order = Order(
                    order_id=f"STRAT:SELL:{order_seq:04d}",
                    strategy="PAPER_MOMENTUM",
                    instrument="NSE:RELIANCE",
                    side=Side.SELL,
                    quantity=10,
                    submitted_at=q_rel.received_ts,
                    order_type=OrderType.MARKET,
                )
                engine.submit_order(sell_order)

    # Generate final report
    summary = engine.generate_report()
    summary["synthetic"] = True
    summary["seed"] = seed
    summary["steps"] = steps
    summary["recorder_hash"] = engine.recorder.stream_hash if engine.recorder else ""
    summary["discrepancy_count"] = len(summary["discrepancies"])

    # Persist summary JSON
    summary_path = output_dir / "paper_demo_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, default=str)

    return summary
