"""Simple fair-value baselines for simulation, not validated price forecasts."""

import math
from decimal import Decimal

from quantum.research.microstructure.features import calculate_book_imbalance, calculate_microprice
from quantum.research.microstructure.models import PriceLevel


def estimate_fair_value(
    bids: list[PriceLevel],
    asks: list[PriceLevel],
    *,
    model: str = "mid",
    ofi: float = 0.0,
    trade_imbalance: float = 0.0,
    coefficient: float = 0.01,
) -> Decimal:
    """Estimate fair using unvalidated contemporaneous features.

    mid = best-quote midpoint; microprice = existing opposite-depth weighted
    microprice; ofi = mid + coefficient * ofi. The short_term scenario is
    microprice + coefficient * (ofi + trade_imbalance + top-book imbalance).
    That linear combination mixes caller-scaled features and is not fitted or
    dimensionally calibrated. OFI and executed-trade imbalance are distinct.
    Float-based existing features are converted via Decimal(str(value)).
    """
    if model not in {"mid", "microprice", "ofi", "short_term"}:
        raise ValueError("unknown fair-value model")
    for name, value in (
        ("ofi", ofi),
        ("trade_imbalance", trade_imbalance),
        ("coefficient", coefficient),
    ):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"{name} must be finite numeric")
    if not -1 <= trade_imbalance <= 1:
        raise ValueError("trade_imbalance must be in [-1, 1]")
    if not bids or not asks:
        raise ValueError("two-sided book required")
    for levels, descending in ((bids, True), (asks, False)):
        for level in levels:
            if (
                not math.isfinite(level.price)
                or level.price <= 0
                or not math.isfinite(level.size)
                or level.size < 0
            ):
                raise ValueError("book levels require finite positive prices and nonnegative sizes")
        for left, right in zip(levels, levels[1:], strict=False):
            if (descending and left.price <= right.price) or (
                not descending and left.price >= right.price
            ):
                raise ValueError("book must be strictly sorted")
    if bids[0].price >= asks[0].price:
        raise ValueError("locked or crossed book cannot establish fair value")
    mid = (Decimal(str(bids[0].price)) + Decimal(str(asks[0].price))) / 2
    if model == "mid":
        return mid
    if model == "ofi":
        return _positive(mid + Decimal(str(coefficient)) * Decimal(str(ofi)))
    micro = Decimal(str(calculate_microprice(bids, asks)["microprice"]))
    if model == "microprice":
        return _positive(micro)
    features = (
        Decimal(str(ofi))
        + Decimal(str(trade_imbalance))
        + Decimal(str(calculate_book_imbalance(bids, asks)))
    )
    return _positive(micro + Decimal(str(coefficient)) * features)


def _positive(value: Decimal) -> Decimal:
    if not value.is_finite() or value <= 0:
        raise ValueError("features cannot produce finite positive fair value")
    return value
