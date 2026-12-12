"""CRR theoretical prices with continuous yield and tree-date American exercise.

Discrete cash dividends are unsupported. Work O(steps**2), memory O(steps),
1..4096 steps allowed. Invalid probabilities require explicitly increasing steps.
Unrepresentable tree nodes/intermediates raise ValueError; binary64 underflow
can erase tiny payoffs. No probability or price clipping is performed.
"""

import math
from numbers import Integral

from .pricing import _exp, _finite, _kind, _log_ratio, _moneyness, _number, bsm_price, intrinsic


def binomial_price(
    spot: float,
    strike: float,
    time: float,
    rate: float,
    volatility: float,
    option_type: str = "CALL",
    dividend: float = 0.0,
    *,
    steps: int = 300,
    exercise_style: str = "EUROPEAN",
    cash_dividends=(),
) -> float:
    """Price with continuous carry; sigma=0 optimizes discounted dated payoffs."""
    spot = _number(spot, "spot", nonnegative=True)
    strike = _number(strike, "strike", nonnegative=True)
    time = _number(time, "time", nonnegative=True)
    rate = _number(rate, "rate")
    volatility = _number(volatility, "volatility", nonnegative=True)
    dividend = _number(dividend, "dividend")
    option_type = _kind(option_type)
    if isinstance(steps, bool) or not isinstance(steps, Integral) or not 1 <= steps <= 4096:
        raise ValueError("steps must be an integer in [1, 4096]")
    steps = int(steps)
    if not isinstance(exercise_style, str) or exercise_style not in ("EUROPEAN", "AMERICAN"):
        raise ValueError("exercise_style must be 'EUROPEAN' or 'AMERICAN'")
    if not isinstance(cash_dividends, (tuple, list)) or len(cash_dividends) != 0:
        raise ValueError("discrete cash_dividends are unsupported; continuous yield only")
    if time == 0:
        return intrinsic(spot, strike, option_type)
    if volatility == 0 or spot == 0 or strike == 0:
        dates = range(steps + 1) if exercise_style == "AMERICAN" else [steps]
        return max(
            bsm_price(spot, strike, time * (i / steps), rate, 0, option_type, dividend)
            for i in dates
        )
    dt = time / steps
    width = _finite(volatility * math.sqrt(dt))
    if dt == 0 or width == 0:
        raise ValueError("unsupported numeric domain: tree time/width underflow")
    drift = _moneyness(1.0, 1.0, dt, rate, dividend)
    if not -width <= drift <= width:
        raise ValueError("invalid CRR probability: increase steps or change parameters")
    # Scale CRR ratio by exp(-width); expm1 resolves up/down near one.
    probability = _exp(drift - width) * -math.expm1(-drift - width) / -math.expm1(-2 * width)
    if not math.isfinite(probability) or not 0 <= probability <= 1:
        raise ValueError("unsupported numeric domain: invalid CRR probability")
    log_spot = math.log(spot)
    _exp(_finite(log_spot + steps * width))
    moneyness = _log_ratio(spot, strike)
    sign = 1 if option_type == "CALL" else -1

    def payoff(level, j):
        move = (2 * j - level) * width
        m = math.fsum((moneyness, move))
        if sign * m <= 0:
            return 0.0
        if m > 0:
            node = _exp(log_spot + move)
            return _finite(node * -math.expm1(-m))
        return _finite(strike * -math.expm1(m))

    values = [payoff(steps, j) for j in range(steps + 1)]
    discount = _exp(_finite(-rate * dt))
    for level in range(steps - 1, -1, -1):
        values = [
            _finite(discount * ((1 - probability) * values[j] + probability * values[j + 1]))
            for j in range(level + 1)
        ]
        if exercise_style == "AMERICAN":
            values = [max(value, payoff(level, j)) for j, value in enumerate(values)]
    return values[0]
