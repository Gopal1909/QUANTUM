"""Milestone 5D Reproducible Demonstration: Options Pricing, Volatility, & Hedging.

Demonstrates:
1. European BSM and Binomial (CRR) pricing convergence and analytical Greeks.
2. Implied volatility inversion via Brent root-finding.
3. Total-variance volatility surface construction and knot interpolation.
4. Historical volatility estimation (Close, Parkinson, Garman-Klass, Rogers-Satchell) and causal regimes.
5. Isolated synthetic funded-long derivative ledger and delayed delta hedging.
6. Multi-parameter scenario stress testing and Taylor-expansion Greek attribution.
"""

import sys
from pathlib import Path

from quantum.research.options.demo import run_options_demo


def main() -> int:
    output_dir = Path("artifacts/options-demo")
    print("=" * 70)
    print("QUANTUM PLATFORM — MILESTONE 5D: OPTIONS RESEARCH DEMONSTRATION")
    print("=" * 70)
    print("Executing synthetic options research pipeline...")

    report = run_options_demo(output_dir=output_dir, seed=42)

    pricing = report["pricing_convergence"]
    print("\n1. Pricing & Greeks (S=100, K=100, T=0.5y, r=0.05, vol=0.25):")
    print(f"   BSM Call Price:      {pricing['bsm_price']:.6f}")
    print(
        f"   CRR (500 steps):     {pricing['crr_500_steps']:.6f} (Abs Error: {pricing['crr_bsm_abs_error_500']:.6e})"
    )
    print(
        f"   Greeks: Delta={pricing['greeks']['delta']:.4f}, Gamma={pricing['greeks']['gamma']:.4f}, Vega={pricing['greeks']['vega']:.4f}"
    )

    iv = report["iv_inversion"]
    print("\n2. Implied Volatility Inversion:")
    print(
        f"   Recovered Sigma:     {iv['recovered_volatility']:.6f} (Converged in {iv['iterations']} iterations)"
    )

    surf = report["volatility_surface"]
    print("\n3. Volatility Surface:")
    print(f"   Active Knots:        {surf['knot_count']}")
    print(f"   Sample Interp IV:    {surf['sample_query_strike_100_t60d']:.4f} (K=100, T=60D)")

    hvol = report["historical_volatility"]
    print("\n4. Historical Volatility & Regimes:")
    print(f"   Latest Close Vol:    {hvol['latest_close_vol']:.4f}")
    print(f"   Causal Regime:       {hvol['latest_regime']}")

    hedge = report["hedging_simulation"]
    print("\n5. Synthetic Delayed Delta Hedging:")
    print(f"   Initial Cash:        Rs {hedge['initial_cash']:,.2f}")
    print(f"   Final NAV:           Rs {hedge['nav']:,.2f}")
    print(f"   Realized Gross P&L:  Rs {hedge['realized_gross']:,.2f}")
    print(f"   Total Fees Paid:     Rs {hedge['total_fees']:,.2f}")
    print(f"   Synthetic Fills:     {hedge['fills_count']}")

    stress = report["stress_testing"]
    print(f"\n6. Portfolio Stress Testing (Base Value = Rs {stress['base_value']:,.2f}):")
    for sc in stress["scenarios"]:
        print(
            f"   - {sc['name']:<22} Stressed NAV: Rs {sc['stressed_value']:>10,.2f} | P&L: Rs {sc['pnl']:>9,.2f} ({sc['pnl_pct']:>6.2f}%)"
        )

    print("\n" + "=" * 70)
    print(f"Summary artifact saved to: {output_dir / 'options_demo_summary.json'}")
    print(
        "DISCLAIMER: All calculations are synthetic research models. Live execution is UNAVAILABLE."
    )
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
