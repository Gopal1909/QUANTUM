"""European BSM implied volatility by bracketed Brent inversion.

Premiums are never clipped. Invalid inputs/out-of-bounds premiums raise
ValueError; valid but unresolved inversions return an explicit status and None
volatility. xtol is an absolute volatility tolerance, not a premium tolerance.
A secondary premium check and local price-resolution check guard false success.
Binary64 premiums at the lower bound cannot distinguish sigma=0 from positive
volatilities rounded to the same price; the boundary answer is conventional and
its ambiguity is returned in limitations. Underflow/near-asymptote plateaus can
likewise make IV unresolvable. Pricing-core unsupported numeric domains raise
ValueError. Continuous-yield European options only, not American market IVs.
"""

import math
from numbers import Integral

from scipy.optimize import brentq

from .pricing import _number, bsm_price, price_bounds


def implied_volatility(
    price: float,
    spot: float,
    strike: float,
    time: float,
    rate: float,
    option_type: str = "CALL",
    dividend: float = 0.0,
    *,
    max_volatility: float = 8.0,
    xtol: float = 1e-10,
    max_iterations: int = 100,
) -> dict:
    """Invert a European premium without altering it."""
    price = _number(price, "price")
    max_volatility = _number(max_volatility, "max_volatility")
    xtol = _number(xtol, "xtol")
    if max_volatility <= 0 or xtol <= 0:
        raise ValueError("max_volatility and xtol must be positive")
    if (
        isinstance(max_iterations, bool)
        or not isinstance(max_iterations, Integral)
        or not 1 <= max_iterations <= 10000
    ):
        raise ValueError("max_iterations must be an integer in [1, 10000]")
    max_iterations = int(max_iterations)
    bounds = price_bounds(spot, strike, time, rate, option_type, dividend)
    if not bounds[0] <= price <= bounds[1]:
        raise ValueError("price is outside European no-arbitrage bounds")

    def objective(sigma):
        return bsm_price(spot, strike, time, rate, sigma, option_type, dividend) - price

    def result(status, sigma=None, model=None, iterations=0):
        limitations = []
        if status == "lower_bound":
            limitations.append("A positive volatility can round to this same lower-bound premium.")
        if status == "precision_limit":
            limitations.append(
                "Premium precision or requested tolerance cannot resolve a reliable IV."
            )
        if status == "not_identifiable":
            limitations.append(
                "Premium is independent of volatility at expiry or collapsed bounds."
            )
        return dict(
            volatility=sigma,
            status=status,
            converged=status in ("converged", "lower_bound"),
            model_price=model,
            residual=None if model is None else model - price,
            iterations=iterations,
            bounds=bounds,
            limitations=limitations,
        )

    def resolved(sigma, model):
        # Require both accurate repricing and distinguishable prices over the
        # requested volatility resolution. This detects ITM rounding plateaus
        # without rejecting identifiable, tiny but representable OTM premiums.
        tolerance = max(32 * math.ulp(price), 1e-8 * min(price - bounds[0], bounds[1] - price))
        if abs(model - price) > tolerance:
            return False
        radius = max(xtol, 4 * math.ulp(sigma))
        left = max(0.0, sigma - radius)
        right = min(max_volatility, sigma + radius)
        return objective(right) > objective(left)

    lower, upper = bounds
    if time == 0 or spot == 0 or strike == 0 or lower == upper:
        return result("not_identifiable", model=lower)
    if price == lower:
        return result("lower_bound", 0.0, lower)
    if price == upper:
        return result("upper_bound")
    high_price = bsm_price(spot, strike, time, rate, max_volatility, option_type, dividend)
    if high_price < price:
        return result("no_bracket", model=high_price)
    if high_price == price:
        if not resolved(max_volatility, high_price):
            return result("precision_limit", model=high_price)
        return result("converged", max_volatility, high_price)
    root, info = brentq(
        objective,
        0,
        max_volatility,
        xtol=xtol,
        maxiter=max_iterations,
        full_output=True,
        disp=False,
    )
    model_price = bsm_price(spot, strike, time, rate, root, option_type, dividend)
    if not info.converged:
        return result("non_converged", model=model_price, iterations=info.iterations)
    if not resolved(root, model_price):
        return result("precision_limit", model=model_price, iterations=info.iterations)
    return result("converged", root, model_price, info.iterations)
