"""Statistical arbitrage research and trading models."""

from .discovery import (
    PairCandidate,
    discover_pairs,
    discover_pairs_full_sample,
    generate_cointegrated_universe,
    rolling_pair_diagnostics,
)
from .research_simulator import ResearchPairsSimulator
from .spread import (
    calculate_spread,
    calculate_zscore,
    estimate_half_life,
    estimate_hedge_ratio,
    rolling_hedge_ratio,
)
from .strategies import (
    BasicPairsTradingStrategy,
    CointegrationPairsStrategy,
    MultiPairPortfolioStrategy,
    RollingHedgeRatioPairsStrategy,
)
from .validation import (
    capacity_and_liquidity_diagnostics,
    parameter_sensitivity_stat_arb,
    walk_forward_stat_arb,
)

__all__ = [
    "BasicPairsTradingStrategy",
    "CointegrationPairsStrategy",
    "MultiPairPortfolioStrategy",
    "PairCandidate",
    "ResearchPairsSimulator",
    "RollingHedgeRatioPairsStrategy",
    "calculate_spread",
    "calculate_zscore",
    "capacity_and_liquidity_diagnostics",
    "discover_pairs",
    "discover_pairs_full_sample",
    "estimate_half_life",
    "estimate_hedge_ratio",
    "generate_cointegrated_universe",
    "parameter_sensitivity_stat_arb",
    "rolling_hedge_ratio",
    "rolling_pair_diagnostics",
    "walk_forward_stat_arb",
]
