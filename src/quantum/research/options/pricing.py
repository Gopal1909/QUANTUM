"""European Black--Scholes--Merton theoretical prices (not executable quotes).

Inputs are finite real scalars: spot/strike/time/volatility are nonnegative,
rate and dividend are annual continuously compounded rates (possibly negative),
and time is in years. Option types are exactly ``CALL`` or ``PUT``.

This is a binary64 core, not arbitrary precision. Log-CDF differences price the
forward-OTM leg; parity recovers the ITM leg without subtracting large CDF terms.
Tiny widths use at-forward symmetry or a midpoint log-CDF derivative expansion.
Prices below binary64's subnormal range round to zero; relative accuracy is not
guaranteed there. Unrepresentable discounted notionals/intermediates or unresolved
tail differences raise ValueError, even if a particular option might be finite.
No price clipping is used to conceal cancellation or enforce arbitrage bounds.
"""

import math
from numbers import Real

from scipy.special import erfcx, log_ndtr


def _number(value: float, name: str, *, nonnegative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number, not a boolean")
    try:
        result = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite real number") from exc
    if not math.isfinite(result) or (nonnegative and result < 0):
        suffix = " nonnegative" if nonnegative else ""
        raise ValueError(f"{name} must be a finite{suffix} real number")
    return result


def _kind(option_type: str) -> str:
    if not isinstance(option_type, str) or option_type not in ("CALL", "PUT"):
        raise ValueError("option_type must be 'CALL' or 'PUT'")
    return option_type


def _finite(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("unsupported numeric domain: intermediate overflow")
    return value


def _exp(value: float) -> float:
    try:
        return _finite(math.exp(value))
    except OverflowError as exc:
        raise ValueError("unsupported numeric domain: exponential overflow") from exc


def _discounted(amount: float, carry: float) -> tuple[float, float]:
    _finite(carry)
    if amount == 0:
        return 0.0, -math.inf
    log_value = _finite(math.log(amount) + carry)
    return (amount if carry == 0 else _exp(log_value)), log_value


def _log_ratio(a: float, b: float) -> float:
    if 0.5 <= a / b <= 2:
        return math.log1p((a - b) / b)
    return math.log(a) - math.log(b)


def _moneyness(spot: float, strike: float, time: float, rate: float, dividend: float) -> float:
    # Subtract exact binary input rates before multiplying: rounding r*T and
    # q*T independently can erase their entire economically meaningful gap.
    from fractions import Fraction

    carry = (Fraction.from_float(rate) - Fraction.from_float(dividend)) * Fraction.from_float(time)
    try:
        carry_value = _finite(float(carry))
    except OverflowError as exc:
        raise ValueError("unsupported numeric domain: carry overflow") from exc
    return _finite(math.fsum((_log_ratio(spot, strike), carry_value)))


def _parity_gap(a: float, b: float, m: float) -> float:
    # m is log(A/B); expm1 retains carry/moneyness below one ulp of A or B.
    return (a if m >= 0 else b) * -math.expm1(-abs(m))


def intrinsic(spot: float, strike: float, option_type: str = "CALL") -> float:
    """Return the nonnegative immediate-exercise payoff."""
    spot = _number(spot, "spot", nonnegative=True)
    strike = _number(strike, "strike", nonnegative=True)
    sign = 1 if _kind(option_type) == "CALL" else -1
    return float(max(sign * (spot - strike), 0.0))


def price_bounds(
    spot: float,
    strike: float,
    time: float,
    rate: float,
    option_type: str = "CALL",
    dividend: float = 0.0,
) -> tuple[float, float]:
    """Return European no-arbitrage bounds, collapsed to the payoff at expiry."""
    spot = _number(spot, "spot", nonnegative=True)
    strike = _number(strike, "strike", nonnegative=True)
    time = _number(time, "time", nonnegative=True)
    rate = _number(rate, "rate")
    dividend = _number(dividend, "dividend")
    option_type = _kind(option_type)
    if time == 0:
        payoff = intrinsic(spot, strike, option_type)
        return payoff, payoff
    a, _ = _discounted(spot, -dividend * time)
    b, _ = _discounted(strike, -rate * time)
    if spot == 0 or strike == 0:
        lower = intrinsic(a, b, option_type)
    else:
        m = _moneyness(spot, strike, time, rate, dividend)
        itm = (m >= 0) if option_type == "CALL" else (m <= 0)
        lower = _parity_gap(a, b, m) if itm else 0.0
    return lower, a if option_type == "CALL" else b


def price_breakdown(
    spot: float,
    strike: float,
    time: float,
    rate: float,
    volatility: float,
    option_type: str = "CALL",
    dividend: float = 0.0,
) -> dict[str, float]:
    """Split theoretical price into immediate intrinsic and residual time value.

    The residual can be negative: a European option cannot exercise early,
    and dividends/financing can reduce its value below today's exercise payoff.
    """
    theoretical = bsm_price(spot, strike, time, rate, volatility, option_type, dividend)
    immediate = intrinsic(spot, strike, option_type)
    return {
        "theoretical_price": theoretical,
        "intrinsic_value": immediate,
        "time_value": theoretical - immediate,
    }


def bsm_price(
    spot: float,
    strike: float,
    time: float,
    rate: float,
    volatility: float,
    option_type: str = "CALL",
    dividend: float = 0.0,
) -> float:
    """Return a European option's theoretical price with continuous carry."""
    spot = _number(spot, "spot", nonnegative=True)
    strike = _number(strike, "strike", nonnegative=True)
    time = _number(time, "time", nonnegative=True)
    rate = _number(rate, "rate")
    volatility = _number(volatility, "volatility", nonnegative=True)
    dividend = _number(dividend, "dividend")
    option_type = _kind(option_type)
    if time == 0:
        return intrinsic(spot, strike, option_type)
    a, log_a = _discounted(spot, -dividend * time)
    b, log_b = _discounted(strike, -rate * time)
    if spot == 0 or strike == 0:
        return intrinsic(a, b, option_type)
    m = _moneyness(spot, strike, time, rate, dividend)
    gap = _parity_gap(a, b, m)
    itm = (option_type == "CALL" and m >= 0) or (option_type == "PUT" and m <= 0)
    if volatility == 0:
        return gap if itm else 0.0
    width = _finite(volatility * math.sqrt(time))
    if width == 0:
        raise ValueError("unsupported numeric domain: volatility-time product underflow")
    if m == 0:
        # At-forward symmetry avoids subtraction of almost equal log CDFs.
        if width < 1e-5:
            log_mass = math.log(width) - math.log(2 * math.pi) / 2 + math.log1p(-width * width / 24)
        else:
            log_mass = math.log(math.erf(width / (2 * math.sqrt(2))))
        return _exp(log_a + log_mass)
    d1 = _finite(m / width + width / 2)
    d2 = _finite(m / width - width / 2)
    if m <= 0:
        lead = float(log_ndtr(d1))
        delta = -m + float(log_ndtr(d2)) - lead
        log_lead = log_a + lead
    else:
        lead = float(log_ndtr(-d2))
        delta = m + float(log_ndtr(-d1)) - lead
        log_lead = log_b + lead
    # The positive leading term is an upper bound on the OTM price. Its
    # log being below the half-min-subnormal threshold proves float underflow;
    # this is not clipping an inaccurately computed negative price.
    if log_lead < -746:
        return gap if itm else 0.0
    if width <= 1e-4 and abs(m) / width < 64:
        # Midpoint integral of the log-CDF derivative; relative truncation
        # error O(width**2), below 1e-9 on this branch. Avoid lost log deltas.
        midpoint = abs(m) / width
        delta = -width * (math.sqrt(2 / math.pi) / float(erfcx(midpoint / math.sqrt(2))) - midpoint)
    _finite(lead)
    _finite(delta)
    if delta >= 0:
        raise ValueError("unsupported numeric domain: unresolved normal tail difference")
    otm = _exp(log_lead + math.log(-math.expm1(delta)))
    return _finite(otm + gap) if itm else otm
