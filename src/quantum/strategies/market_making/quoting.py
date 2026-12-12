"""Pure quote math for research simulations, not an execution interface."""

import math
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal


def quote_prices(
    fair: Decimal,
    inventory_deviation: int,
    sigma: float,
    *,
    policy: str = "fixed",
    tick: Decimal = Decimal("0.05"),
    half_spread: Decimal = Decimal("0.1"),
    gamma: float = 0.1,
    k: float = 10.0,
    horizon: float = 1.0,
    min_spread: Decimal = Decimal("0.05"),
) -> tuple[Decimal, Decimal]:
    """Return outward-rounded, positive bid/ask prices or raise ``ValueError``.

    ``fair`` is supplied by the caller; microprice/ofi policies do not compute it.
    Sigma is absolute price / sqrt(second), horizon seconds, gamma inverse cash,
    and k inverse price. Inventory is deviation from the caller's target.
    The Avellaneda–Stoikov formula is theoretical, not a calibrated fill model.
    Impossible positive quotes are rejected, never silently clamped.
    """
    if policy not in {"fixed", "inventory", "microprice", "ofi", "avellaneda"}:
        raise ValueError("unknown quoting policy")
    if type(inventory_deviation) is not int:
        raise ValueError("inventory_deviation must be an integer")
    for name, value, strictly_positive in (
        ("fair", fair, True),
        ("tick", tick, True),
        ("half_spread", half_spread, False),
        ("min_spread", min_spread, True),
    ):
        if not isinstance(value, Decimal) or not value.is_finite():
            raise ValueError(f"{name} must be a finite Decimal")
        if value < 0 or (strictly_positive and value == 0):
            raise ValueError(f"{name} outside its domain")
    for name, value in (("sigma", sigma), ("gamma", gamma), ("k", k), ("horizon", horizon)):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"{name} must be finite numeric")
        if value < 0 or (name == "k" and value == 0):
            raise ValueError(f"{name} outside its domain")
    if policy != "fixed":
        fair -= (
            Decimal(str(gamma))
            * inventory_deviation
            * Decimal(str(sigma)) ** 2
            * Decimal(str(horizon))
        )
    if policy == "avellaneda":
        ratio = gamma / k
        if math.isinf(ratio):
            liquidity = (math.log(gamma) - math.log(k)) / gamma
        else:
            liquidity = 1 / k if ratio == 0 else math.log1p(ratio) / gamma
        if not math.isfinite(liquidity):
            raise ValueError("Avellaneda half-width exceeds numeric range")
        half_spread = Decimal(str(gamma)) * Decimal(str(sigma)) ** 2 * Decimal(
            str(horizon)
        ) / 2 + Decimal(str(liquidity))
    half_spread = max(half_spread, min_spread / 2)
    bid = ((fair - half_spread) / tick).to_integral_value(rounding=ROUND_FLOOR) * tick
    ask = ((fair + half_spread) / tick).to_integral_value(rounding=ROUND_CEILING) * tick
    if not bid.is_finite() or not ask.is_finite() or bid <= 0 or ask <= bid:
        raise ValueError("parameters cannot produce positive ordered quotes")
    return bid, ask
