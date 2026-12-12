"""European continuous-yield diagnostics, not executable arbitrage signals.

Matching maturity, underlying, strike and settlement are assumed. Quotes are
not certified synchronized, fresh or executable. Fees, financing constraints,
borrow, discrete dividends and early exercise are not modelled.
"""

from quantum.research.options.pricing import _finite, _number, price_bounds


def _assumptions(exercise_style, discrete_dividends):
    if exercise_style != "EUROPEAN":
        raise ValueError("exercise_style must be EUROPEAN; American parity unsupported")
    if discrete_dividends is not None:
        raise ValueError("discrete_dividends are unsupported; continuous yield only")


def parity_residual(
    call: float,
    put: float,
    spot: float,
    strike: float,
    time: float,
    rate: float,
    dividend: float = 0.0,
    *,
    exercise_style: str = "EUROPEAN",
    discrete_dividends: object = None,
) -> dict:
    """Observed C-P minus S exp(-qT)-K exp(-rT), without a trade alert."""
    _assumptions(exercise_style, discrete_dividends)
    call = _number(call, "call", nonnegative=True)
    put = _number(put, "put", nonnegative=True)
    call_bounds = price_bounds(spot, strike, time, rate, "CALL", dividend)
    put_bounds = price_bounds(spot, strike, time, rate, "PUT", dividend)
    # Lower bounds preserve tiny carry gaps better than subtracting notionals.
    theoretical = _finite(call_bounds[0] - put_bounds[0])
    if time == 0 or (rate == 0 and dividend == 0):
        theoretical = _finite(spot - strike)
    observed = _finite(call - put)
    return {
        "observed": observed,
        "theoretical": theoretical,
        "residual": _finite(observed - theoretical),
        "call_bounds": call_bounds,
        "put_bounds": put_bounds,
    }


def quote_parity_interval(
    call_bid: float,
    call_ask: float,
    put_bid: float,
    put_ask: float,
    spot: float,
    strike: float,
    time: float,
    rate: float,
    dividend: float = 0.0,
    *,
    exercise_style: str = "EUROPEAN",
    discrete_dividends: object = None,
) -> dict:
    """Return [Cbid-Pask-theory, Cask-Pbid-theory], not an arbitrage trade."""
    call_bid = _number(call_bid, "call_bid", nonnegative=True)
    call_ask = _number(call_ask, "call_ask", nonnegative=True)
    put_bid = _number(put_bid, "put_bid", nonnegative=True)
    put_ask = _number(put_ask, "put_ask", nonnegative=True)
    if call_bid > call_ask or put_bid > put_ask:
        raise ValueError("crossed call_bid/call_ask or put_bid/put_ask")
    result = parity_residual(
        call_bid,
        put_ask,
        spot,
        strike,
        time,
        rate,
        dividend,
        exercise_style=exercise_style,
        discrete_dividends=discrete_dividends,
    )
    theoretical = result["theoretical"]
    lower = _finite(call_bid - put_ask - theoretical)
    upper = _finite(call_ask - put_bid - theoretical)
    warnings = [
        "Diagnostic only; not executable arbitrage. Quotes may be asynchronous; "
        "fees, borrow, funding and execution constraints are excluded."
    ]
    for name, bid, ask in [("call", call_bid, call_ask), ("put", put_bid, put_ask)]:
        lo, hi = result[f"{name}_bounds"]
        if bid < lo or ask > hi:
            warnings.append(f"{name} quote endpoint outside European price bounds")
    return {
        "theoretical": theoretical,
        "residual_interval": (lower, upper),
        "contains_zero": lower <= 0 <= upper,
        "call_bounds": result["call_bounds"],
        "put_bounds": result["put_bounds"],
        "warnings": warnings,
    }


def forward_price(
    spot: float,
    time: float,
    rate: float,
    dividend: float = 0.0,
    *,
    discrete_dividends: object = None,
) -> float:
    """Theoretical delivery price S exp((r-q)T), continuous dividend yield only."""
    from quantum.research.options.pricing import _discounted, _moneyness

    _assumptions("EUROPEAN", discrete_dividends)
    spot = _number(spot, "spot", nonnegative=True)
    time = _number(time, "time", nonnegative=True)
    rate = _number(rate, "rate")
    dividend = _number(dividend, "dividend")
    carry = _moneyness(1.0, 1.0, time, rate, dividend)
    return _discounted(spot, carry)[0]


def strike_diagnostics(strikes: list[float], call_prices: list[float]) -> dict:
    """Descriptive same-expiry call shape checks; preserve the supplied grid.

    Monotonic violations index the left edge; convexity violations index the
    interior strike. Slopes, not raw second differences, handle unequal spacing.
    This does not establish executable arbitrage or certify global absence of it.
    """
    if not isinstance(strikes, (list, tuple)) or not isinstance(call_prices, (list, tuple)):
        raise ValueError("strikes and call_prices must be sequences")
    if len(strikes) != len(call_prices) or len(strikes) < 3:
        raise ValueError("grid requires at least three matching strikes and call_prices")
    strikes = [_number(value, "strikes") for value in strikes]
    call_prices = [_number(value, "call_prices", nonnegative=True) for value in call_prices]
    if any(value <= 0 for value in strikes) or any(
        right <= left for left, right in zip(strikes, strikes[1:], strict=False)
    ):
        raise ValueError("strikes must be positive and strictly increasing; no grid repair")
    slopes = [
        _finite((call_prices[i + 1] - call_prices[i]) / (strikes[i + 1] - strikes[i]))
        for i in range(len(strikes) - 1)
    ]
    monotonic = [i for i, slope in enumerate(slopes) if slope > 0]
    convexity = [i + 1 for i in range(len(slopes) - 1) if slopes[i + 1] < slopes[i]]
    return {
        "slopes": slopes,
        "is_monotonic": not monotonic,
        "is_convex": not convexity,
        "monotonic_violations": monotonic,
        "convexity_violations": convexity,
    }
