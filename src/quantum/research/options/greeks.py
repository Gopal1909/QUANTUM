"""European BSM sensitivities, not executable quotes or hedge instructions.

Theta is time-passage decay per YEAR (-dV/dT). Vega and rho are per 1.0
annual volatility/rate, not per percentage point. Continuous dividend yield
only. Singular boundaries are refused rather than assigned smooth Greeks.
"""

import math

from scipy.special import ndtr

from quantum.research.options.pricing import _exp, _finite, _kind, _moneyness, _number


def _inputs(
    spot, strike, time, rate, volatility, option_type, dividend, exercise_style, discrete_dividends
):
    if exercise_style != "EUROPEAN":
        raise ValueError("exercise_style must be EUROPEAN; American Greeks unsupported")
    if discrete_dividends is not None:
        raise ValueError("discrete_dividends are unsupported; continuous yield only")
    values = []
    for name, value in [
        ("spot", spot),
        ("strike", strike),
        ("time", time),
        ("volatility", volatility),
    ]:
        value = _number(value, name)
        if value <= 0:
            raise ValueError(f"{name} must be strictly positive; boundary Greeks unsupported")
        values.append(value)
    return (
        *values[:3],
        _number(rate, "rate"),
        values[3],
        _kind(option_type),
        _number(dividend, "dividend"),
    )


def analytic_greeks(
    spot: float,
    strike: float,
    time: float,
    rate: float,
    volatility: float,
    option_type: str = "CALL",
    dividend: float = 0.0,
    *,
    exercise_style: str = "EUROPEAN",
    discrete_dividends: object = None,
) -> dict[str, float]:
    """Return delta, gamma, theta/year, vega/unit sigma and rho/unit rate.

    Refuse underflowed normal density/CDF intermediates: multiplying them by
    notionals afterwards can silently lose representable tail sensitivities.
    This conservative domain restriction applies to ITM and OTM options alike.
    """
    spot, strike, time, rate, volatility, option_type, dividend = _inputs(
        spot,
        strike,
        time,
        rate,
        volatility,
        option_type,
        dividend,
        exercise_style,
        discrete_dividends,
    )
    root = math.sqrt(time)
    width = _finite(volatility * root)
    if width == 0:
        raise ValueError("unsupported numeric domain: volatility-time product underflow")
    d1 = _finite(_moneyness(spot, strike, time, rate, dividend) / width + width / 2)
    d2 = _finite(d1 - width)
    sign = 1 if option_type == "CALL" else -1
    dq, dr = _exp(_finite(-dividend * time)), _exp(_finite(-rate * time))
    density = math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi)
    n1, n2 = float(ndtr(sign * d1)), float(ndtr(sign * d2))
    # Zero normal intermediates do not prove zero notional-scaled Greeks.
    # Fail closed until a log/scaled tail implementation is supported.
    if density == 0 or n1 == 0 or n2 == 0:
        raise ValueError("unsupported numeric domain: unresolved normal tail underflow")
    denominator = _finite(spot * width)
    if denominator == 0:
        raise ValueError("unsupported numeric domain: gamma denominator underflow")
    result = {
        "delta": sign * dq * n1,
        "gamma": dq * density / denominator,
        "theta": -spot * dq * density * volatility / (2 * root)
        - sign * rate * strike * dr * n2
        + sign * dividend * spot * dq * n1,
        "vega": spot * dq * density * root,
        "rho": sign * strike * time * dr * n2,
    }
    return {name: _finite(value) for name, value in result.items()}


def numerical_greeks(
    spot: float,
    strike: float,
    time: float,
    rate: float,
    volatility: float,
    option_type: str = "CALL",
    dividend: float = 0.0,
    *,
    exercise_style: str = "EUROPEAN",
    relative_bump: float = 1e-4,
    discrete_dividends: object = None,
) -> dict[str, float]:
    """Independent central price differences in the same units as analytic_greeks.

    Positive inputs use relative steps capped at half their value. Rate uses
    max(1, abs(rate)) as scale, so the central difference works at zero rate.
    This is a binary64 check, not a guarantee of tail/near-singularity accuracy.
    """
    from quantum.research.options.pricing import bsm_price

    spot, strike, time, rate, volatility, option_type, dividend = _inputs(
        spot,
        strike,
        time,
        rate,
        volatility,
        option_type,
        dividend,
        exercise_style,
        discrete_dividends,
    )
    relative_bump = _number(relative_bump, "relative_bump")
    if relative_bump <= 0:
        raise ValueError("relative_bump must be strictly positive")
    base = [spot, strike, time, rate, volatility]
    center = bsm_price(*base, option_type, dividend)
    pairs = {}
    for index in (0, 2, 3, 4):
        value = base[index]
        step = relative_bump * (max(1.0, abs(value)) if index == 3 else value)
        if index != 3:
            step = min(step, value / 2)
        up, down = base.copy(), base.copy()
        up[index], down[index] = value + step, value - step
        if not (math.isfinite(step) and down[index] < value < up[index]):
            raise ValueError("unsupported numeric domain: unresolvable relative_bump")
        if index == 0 and (step * step == 0 or not math.isfinite(step * step)):
            raise ValueError("unsupported numeric domain: squared spot bump")
        pairs[index] = (
            bsm_price(*up, option_type, dividend),
            bsm_price(*down, option_type, dividend),
            step,
        )
    high, low, step = pairs[0]
    result = {
        "delta": (high - low) / (2 * step),
        "gamma": ((high - center) + (low - center)) / step**2,
    }
    for index, name, sign in [(2, "theta", -1), (3, "rho", 1), (4, "vega", 1)]:
        high, low, step = pairs[index]
        result[name] = sign * (high - low) / (2 * step)
    return {name: _finite(value) for name, value in result.items()}


def aggregate_greeks(
    positions: list[tuple[dict, int, float]],
    underlying_quantity: float = 0.0,
) -> dict[str, float]:
    """Sum per-unit sensitivities times signed contracts times contract multiplier.

    Underlying units contribute only delta. This is sensitivity aggregation,
    not valuation, margin calculation or an execution recommendation.
    """
    from numbers import Integral

    if not isinstance(positions, list):
        raise ValueError("positions must be a list of (Greeks, quantity, multiplier) tuples")
    underlying_quantity = _number(underlying_quantity, "underlying_quantity")
    result: dict[str, float] = dict.fromkeys(("delta", "gamma", "theta", "vega", "rho"), 0.0)
    for position in positions:
        if not isinstance(position, tuple) or len(position) != 3:
            raise ValueError("positions must contain (Greeks, quantity, multiplier) tuples")
        greeks, quantity, multiplier = position
        if not isinstance(greeks, dict) or not result.keys() <= greeks.keys():
            raise ValueError("Greek dictionary must contain delta, gamma, theta, vega, rho")
        if isinstance(quantity, bool) or not isinstance(quantity, Integral):
            raise ValueError("quantity must be an integer, not boolean")
        quantity = _number(quantity, "quantity")
        multiplier = _number(multiplier, "multiplier")
        if multiplier <= 0:
            raise ValueError("multiplier must be positive")
        for key in result:
            term = _finite(_number(greeks[key], key) * quantity * multiplier)
            result[key] = _finite(result[key] + term)
    result["delta"] = _finite(result["delta"] + underlying_quantity)
    return result
