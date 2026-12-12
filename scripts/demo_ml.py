"""Milestone 5E Reproducible Demonstration: Machine Learning Research Pipeline.

Demonstrates:
1. Synthetic financial series with planted signal and noise benchmark.
2. Causal point-in-time feature extraction and forward-return target construction.
3. Chronological train/test split preventing future leakage.
4. Statistical baseline comparisons (Zero-return, Historical Mean vs Ridge vs Random Forest).
5. Negative control experiment on pure noise to ensure edge is not manufactured.
6. Chronological walk-forward cross validation with out-of-sample metrics.
7. Multiple-testing safeguards (Benjamini-Hochberg FDR control & Deflated Sharpe Ratio).
8. Feature distribution drift detection.
"""

import sys
from pathlib import Path

from quantum.ml.demo import run_ml_demo


def main() -> int:
    output_dir = Path("artifacts/ml-demo")
    print("=" * 70)
    print("QUANTUM PLATFORM — MILESTONE 5E: MACHINE LEARNING RESEARCH DEMO")
    print("=" * 70)
    print("Executing quantitative ML research pipeline...")

    report = run_ml_demo(output_dir=output_dir, seed=42)

    print("\n1. Dataset Summary:")
    print(f"   Samples:             {report['n_samples']} clean observations")
    print(
        f"   Features:            {report['feature_count']} causal technical & volatility features"
    )
    print(f"   Dataset SHA-256:     {report['dataset_hash'][:16]}...")

    comp = report["baseline_comparison"]
    print("\n2. Out-of-Sample Model Benchmarking (Planted Signal):")
    print(
        f"   - Zero Return (Naive):   RMSE = {comp['zero_return']['rmse']:.6f} | R2 = {comp['zero_return']['r2']:.4f}"
    )
    print(
        f"   - Historical Mean:       RMSE = {comp['historical_mean']['rmse']:.6f} | R2 = {comp['historical_mean']['r2']:.4f}"
    )
    print(
        f"   - Ridge Regressor:       RMSE = {comp['ridge']['rmse']:.6f} | R2 = {comp['ridge']['r2']:.4f} | Dir Acc = {comp['ridge']['directional_accuracy'] * 100:.1f}%"
    )
    print(
        f"   - Random Forest:         RMSE = {comp['random_forest']['rmse']:.6f} | R2 = {comp['random_forest']['r2']:.4f} | Dir Acc = {comp['random_forest']['directional_accuracy'] * 100:.1f}%"
    )

    noise = report["pure_noise_experiment"]
    print("\n3. Negative Control Experiment (Pure Noise Benchmark):")
    print(f"   - Test RMSE:             {noise['rmse']:.6f}")
    print(f"   - Test R2:               {noise['r2']:.4f} (Near-zero confirms no false edge)")
    print(f"   - Directional Accuracy:  {noise['directional_accuracy'] * 100:.1f}% (Random ~50%)")

    wf = report["walk_forward_validation"]
    print("\n4. Chronological Walk-Forward Cross Validation:")
    print(f"   - Splits:                {wf['n_splits']} sequential expanding folds")
    print(f"   - Mean Out-of-Sample R2: {wf['mean_r2']:.4f}")
    print(f"   - Mean Directional Acc:  {wf['mean_directional_accuracy'] * 100:.1f}%")

    mt = report["multiple_testing"]
    print("\n5. Multiple-Testing & Overfitting Controls:")
    print(
        f"   - FDR Discoveries (BH):  {mt['fdr_significant_count']} / 10 hypotheses passed FDR 5%"
    )
    print(
        f"   - Deflated Sharpe Ratio: {mt['deflated_sharpe_ratio']:.4f} (Penalized for {mt['num_trials_penalized']} trials)"
    )

    drift = report["drift_monitoring"]
    print("\n6. Feature Distribution Drift Monitoring (Train vs Test):")
    print(
        f"   - Drift Detected:        {drift['drift_detected']} ({drift['drifting_count']} features flagged)"
    )

    print("\n" + "=" * 70)
    print(f"Summary artifact saved to: {output_dir / 'ml_demo_summary.json'}")
    print(
        "DISCLAIMER: All calculations are synthetic research models. Live execution is UNAVAILABLE."
    )
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
