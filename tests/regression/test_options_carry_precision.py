"""Independent-review carry cancellation reproducer."""

import math
from decimal import Decimal, localcontext

import pytest

from quantum.research.options.pricing import bsm_price, price_bounds


@pytest.mark.parametrize("spot", [100.0, 1e16])
def test_adjacent_rates_preserve_deterministic_carry_and_parity(spot):
    rate = math.nextafter(0.1, math.inf)
    dividend = 0.1
    time = 3.0
    with localcontext() as ctx:
        ctx.prec = 100
        s, t, r, q = map(Decimal.from_float, (spot, time, rate, dividend))
        expected = float(s * (-q * t).exp() * (1 - (-(r - q) * t).exp()))
    call = bsm_price(spot, spot, time, rate, 0.0, "CALL", dividend)
    lower, _ = price_bounds(spot, spot, time, rate, "CALL", dividend)
    assert call == pytest.approx(expected, rel=2e-14, abs=0)
    assert lower == pytest.approx(expected, rel=2e-14, abs=0)
    call = bsm_price(spot, spot, time, rate, 1e-18, "CALL", dividend)
    put = bsm_price(spot, spot, time, rate, 1e-18, "PUT", dividend)
    assert call - put == pytest.approx(expected, rel=2e-14, abs=0)
