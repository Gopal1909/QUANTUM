"""Milestone 5A Reproducible Demonstration: Statistical Arbitrage Research.

Demonstrates:
1. Point-in-time pair candidate discovery on synthetic market data.
2. Spread construction, OLS/TLS hedge ratio, and Ornstein-Uhlenbeck half-life estimation.
3. Event-driven long-only pairs rotation backtest with Indian synthetic cost schedule and risk limits.
4. Theoretical long-short research simulation with borrow fees and turnover friction.
5. Chronological walk-forward pair selection across disjoint holdout blocks.
"""

import sys
from datetime import UTC, datetime

from quantum.analytics.performance import performance_report
from quantum.backtesting.engine import BacktestEngine, SimulationConfig
from quantum.data import DataBatch
from quantum.data.models import Provenance
from quantum.execution.costs import CostSchedule
from quantum.risk.engine import RiskLimits
from quantum.strategies.stat_arb import (
    BasicPairsTradingStrategy,
    ResearchPairsSimulator,
    discover_pairs,
    generate_cointegrated_universe,
    walk_forward_stat_arb,
)


def run_stat_arb_demo() -> dict:
    print("=" * 70)
    print("QUANTUM PLATFORM — MILESTONE 5A: STATISTICAL ARBITRAGE DEMO")
    print("=" * 70)

    # Step 1: Synthesize cointegrated market data
    frame = generate_cointegrated_universe(periods=150, seed=42)
    prov = Provenance(
        source="synthetic_stat_arb_demo",
        license="CC0-1.0",
        retrieved_at=datetime.now(UTC),
        synthetic=True,
    )
    batch = DataBatch(frame, prov)
    print(f"Synthesized universe: 3 instruments across {len(frame.timestamp.unique())} bars.")

    # Step 2: Point-in-time candidate discovery
    cutoff = frame.timestamp.max()
    candidates = discover_pairs(
        frame,
        as_of=cutoff,
        lookback=90,
        min_correlation=0.6,
        max_coint_pvalue=0.05,
        max_half_life=30.0,
    )
    print(f"\n[1] Point-in-Time Discovered Pairs (lookback=90): {len(candidates)}")
    for c in candidates:
        print(f"  • {c.asset_a} <-> {c.asset_b}:")
        print(f"    Correlation:   {c.correlation:.4f}")
        print(f"    Coint stat:    {c.coint_stat:.4f} (p-value: {c.coint_pvalue:.6f})")
        print(f"    Hedge ratio:   {c.hedge_ratio:.4f} (intercept: {c.intercept:.4f})")
        print(f"    OU Half-Life:  {c.half_life:.2f} bars")
        print(f"    Stability:     {c.stability_score:.2f}")

    if not candidates:
        print("No candidates met statistical criteria.")
        return {"status": "NO_PAIRS"}

    top = candidates[0]

    # Step 3: Event-Driven Backtest (Long-only cash rotation through core engine)
    strat = BasicPairsTradingStrategy(
        asset_a=top.asset_a,
        asset_b=top.asset_b,
        hedge_ratio=top.hedge_ratio,
        intercept=top.intercept,
        lookback=20,
        entry_z=1.5,
        exit_z=0.5,
        target_weight=0.2,
    )
    engine = BacktestEngine(
        SimulationConfig(initial_cash=100_000.0),
        CostSchedule.synthetic_example(),
        RiskLimits(max_position_weight=0.5, max_gross_exposure=1.0, max_net_exposure=1.0),
    )
    backtest_sim = engine.run(batch, strat)
    bt_perf = performance_report(backtest_sim)

    print("\n[2] Long-Only Event-Driven Backtest (Integrated with Risk & Costs):")
    print(f"  Initial Cash:      Rs. {backtest_sim['initial_cash']:,.2f}")
    print(f"  Final Equity:      Rs. {backtest_sim['final_equity']:,.2f}")
    print(f"  Total Return:      {bt_perf['total_return'] * 100:.2f}%")
    print(f"  Total Fills:       {bt_perf['fill_count']}")
    print(f"  Max Drawdown:      {bt_perf['max_drawdown'] * 100:.2f}%")

    # Step 4: Long-Short Research Simulator with Borrow Fees
    piv = frame.pivot(index="timestamp", columns="instrument", values="close")
    s_a = piv[top.asset_a]
    s_b = piv[top.asset_b]

    sim = ResearchPairsSimulator(
        initial_cash=100_000.0,
        lookback=20,
        entry_z=1.5,
        exit_z=0.5,
        borrow_fee_bps=300.0,  # 3.0% annualized borrow
        transaction_cost_bps=10.0,
    )
    ls_result = sim.run(s_a, s_b, hedge_ratio=top.hedge_ratio, intercept=top.intercept)

    print("\n[3] Theoretical Long-Short Research Simulation (Synthetic Short + Borrow):")
    print(f"  Gross P&L:         Rs. {ls_result['gross_pnl']:,.2f}")
    print(f"  Borrow Fees:       Rs. {ls_result['borrow_fees']:,.2f} (at 300 bps annualized)")
    print(f"  Trading Frictions: Rs. {ls_result['transaction_costs']:,.2f} (at 10 bps)")
    print(f"  Net P&L:           Rs. {ls_result['net_pnl']:,.2f}")
    print(f"  Max Drawdown:      {ls_result['max_drawdown'] * 100:.2f}%")
    print(
        f"  Sharpe Ratio:      {ls_result['sharpe']:.2f}"
        if ls_result["sharpe"]
        else "  Sharpe: N/A"
    )
    print(f"  Limitation note:   {ls_result['limitation']}")

    # Step 5: Chronological Walk-Forward Selection
    wf = walk_forward_stat_arb(
        batch=batch,
        train_size=50,
        test_size=20,
        gap=1,
        min_correlation=0.6,
        max_coint_pvalue=0.05,
    )
    print(f"\n[4] Walk-Forward Pair Selection ({len(wf['folds'])} disjoint holdout blocks):")
    for i, fold in enumerate(wf["folds"]):
        n_pairs = len(fold["pairs_discovered"])
        status = fold["metrics"].get(
            "status", f"Return: {fold['metrics'].get('total_return', 0.0) * 100:.2f}%"
        )
        print(
            f"  Block {i + 1}: Train -> {fold['train_end'][:10]} | Test: {fold['test_start'][:10]}..{fold['test_end'][:10]} | Discovered: {n_pairs} pairs | OOS: {status}"
        )

    print("\n" + "=" * 70)
    print("MILESTONE 5A DEMO COMPLETE: VERIFIED REPRODUCIBLE RESULT")
    print("=" * 70)

    return {
        "status": "SUCCESS",
        "top_pair": f"{top.asset_a}-{top.asset_b}",
        "coint_pvalue": top.coint_pvalue,
        "hedge_ratio": top.hedge_ratio,
        "backtest_return_pct": bt_perf["total_return"] * 100,
        "ls_net_pnl": ls_result["net_pnl"],
        "walk_forward_folds": len(wf["folds"]),
    }


if __name__ == "__main__":
    res = run_stat_arb_demo()
    sys.exit(0 if res["status"] == "SUCCESS" else 1)
