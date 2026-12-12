# QUANTUM — Milestone 5E
# Machine Learning for Quantitative Trading Research Platform

## Status: ACCEPTED (Synthetic Research Scope)

Milestone 5E implements an institutional-style quantitative machine learning research platform within the QUANTUM repository. The architecture emphasizes causal data contracts, strict chronological validation without lookahead leakage, statistical safeguards against multiple-testing bias, fold-safe feature engineering, and reproducible experiment tracking.

---

## 1. Subsystem Architecture

```
src/quantum/ml/
    ├── __init__.py
    ├── data/
    │   ├── datasets.py          # MLDataset with available_at timestamps & content hash
    │   └── labels.py            # Forward returns, direction, forward volatility
    ├── features/
    │   ├── builder.py           # Strictly causal technical, volume, and volatility features
    │   └── selection.py         # Fold-safe feature selection and stability metrics
    ├── models/
    │   ├── baselines.py         # Naive benchmarks (Zero-return, Historical Mean, Majority Class)
    │   ├── linear.py            # Regularized Ridge, Lasso, ElasticNet, Logistic Regression
    │   ├── tree.py              # Random Forest, Gradient Boosting, HistGradientBoosting
    │   └── regime.py            # Calibrated market regime classification model
    ├── training/
    │   └── pipeline.py          # MLPipeline with fold-safe scaling and metrics
    ├── validation/
    │   ├── splits.py            # TimeSeriesSplitter (expanding/rolling) and PurgedKFold (with embargo)
    │   ├── walk_forward.py      # Chronological walk-forward cross-validation runner
    │   └── safeguards.py        # Benjamini-Hochberg FDR control & Deflated Sharpe Ratio
    ├── monitoring/
    │   └── drift.py             # Kolmogorov-Smirnov feature distribution drift detection
    ├── registry/
    │   └── artifacts.py         # ModelArtifact with SHA-256 integrity hash & ModelRegistry
    ├── strategy/
    │   └── prediction_strategy.py # Adapter connecting ML forecasts to Strategy SDK & RiskGate
    └── demo.py                  # End-to-end reproducible research demonstration
```

---

## 2. Key Mathematical & Engineering Components

### A. Point-in-Time Data Container (`MLDataset`)
- Requiress DatetimeIndex with explicit timezone awareness.
- Tracks `available_at` timestamp for every observation.
- Strict causality invariant: raises `ValueError` if `available_at < event_timestamp`.
- Deterministic SHA-256 content hash covering features, targets, and availability timestamps.
- Causal slicing: `.as_of(cutoff)` filters observations strictly available at decision time.

### B. Target Engineering (`labels.py`)
- Forward log returns: $r_{t, t+h} = \ln(P_{t+h} / P_t)$ for $h \in \{1, 5, 10, 20\}$.
- Forward direction: binary ($>0$) or ternary deadband ($> \delta$, $< -\delta$).
- Forward realized volatility over horizon $h$: $\sigma_{\text{fwd}} = \sqrt{252} \cdot \text{std}(\text{returns}_{t+1..t+h})$.
- All targets explicitly tag `attrs["target_label"] = True` and mask trailing $h$ rows with `NaN`.

### C. Causal Feature Engineering (`builder.py`)
- Lagged returns ($k \in \{1, 5, 10, 20\}$).
- Rolling 20-bar realized volatility.
- Parkinson range-based volatility proxy: $\sqrt{\frac{1}{4 \ln 2} (\ln(H/L))^2} \times \sqrt{252}$.
- Volume momentum ratio: $V_t / \text{mean}(V_{t-19..t})$.
- MACD trend strength proxy: $(EMA_{12} - EMA_{26}) / P_t$.
- Future-perturbation invariance: altering bar $t+1$ leaves feature values at $t$ strictly unchanged.

### D. Time-Series Validation & Purging (`splits.py`, `walk_forward.py`)
- Chronological expanding and rolling window time-series splits.
- `PurgedKFold`:
  - Purges training samples whose forward target intervals overlap the test block ($T_{\text{label\_end}} \ge T_{\text{test\_start}}$).
  - Embargoes post-test observations within a configurable buffer window ($T_{\text{train}} > T_{\text{test\_end}} + \text{embargo}$) to eliminate residual autocorrelation leakage.
- Sequential walk-forward evaluation across folds without lookahead contamination.

### E. Multiple-Testing & Overfitting Controls (`safeguards.py`)
- **Benjamini-Hochberg FDR:** Controls false discovery rate when testing multiple strategy configurations or feature hypotheses.
- **Deflated Sharpe Ratio (DSR):** Computes $P(\text{SR}^* > 0)$ accounting for the number of tested trials $N$, variance of trials $\sigma^2_{\text{trials}}$, sample size $T$, skewness, and kurtosis.

### F. Models & Fold-Safe Preprocessing (`pipeline.py`, `baselines.py`, `linear.py`, `tree.py`)
- Standardizes features strictly using training-fold statistics (`StandardScaler.fit_transform(X_train)`).
- Naive baselines for comparative evaluation: Zero-return, Historical Mean, Majority Class.
- Model implementations: Ridge, Lasso, ElasticNet, Logistic Regression, Random Forest, Gradient Boosting, HistGradientBoosting.

### G. Strategy Integration & Risk Enforcement (`prediction_strategy.py`)
- Generates standardized allocation signals from model return predictions.
- Enforces the long-only cash-equity boundary: non-positive predictions produce 0.0 target weight.
- Mandatory RiskGate evaluation: all orders must pass through existing risk checks.

---

## 3. Demonstration & Reproducibility

- Script: `scripts/demo_ml.py`
- CLI command: `quantum ml-demo --output artifacts/ml-demo --seed 42`
- Persists: `artifacts/ml-demo/ml_demo_summary.json`
- Includes a **Negative Control Experiment (Pure Noise Benchmark)**:
  - Demonstrates that when trained on pure Gaussian noise, the pipeline produces $R^2 \approx 0.0$ and directional accuracy $\approx 50\%$, verifying that the system does not manufacture spurious trading edge.

---

## 4. Verification Evidence

- Total ML unit & integration tests: **23 passed**.
- Full test suite: **1,391 passed in 91.97s**.
- Static security scan: **210 files scanned, 0 findings** (verified by `scripts/scan_current.py`).
- Ruff linter & formatter: **All checks passed, 210 files clean**.

---

## 5. Explicit Limitations

- All market data, features, targets, and predictions in this milestone are synthetic research demonstrations.
- Statistical predictability does not guarantee economic profitability after real-world slippage, execution latency, and liquidity constraints.
- Live execution remains structurally **UNAVAILABLE**.
