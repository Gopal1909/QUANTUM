"""Tail probabilities may underflow before representable notional-scaled Greeks.

Independent 100-digit reference for CALL, T=1, r=q=0, sigma=.4:
S=1e300, K=1e308: theta=-2.3781298986165876e-158,
vega=1.1890649493082937e-157, rho=2.5696565504773773e-159.
S=1e150, K=1e158: theta=-2.3781298986165876e-308,
vega=1.1890649493082937e-307, rho=2.5696565504773773e-309.

Explicit numeric-domain refusal is safer than silently returning zero. The
same density underflow affects PUT and mirrored spot/strike tails, including
ITM options whose delta and rho would otherwise hide lost theta and vega.
"""

import pytest

from quantum.research.options.greeks import analytic_greeks


@pytest.mark.parametrize("spot,strike", [(1e300, 1e308), (1e150, 1e158)])
@pytest.mark.parametrize("kind", ["CALL", "PUT"])
@pytest.mark.parametrize("mirror", [False, True])
def test_analytic_greeks_refuse_unresolved_scaled_normal_tails(spot, strike, kind, mirror):
    if mirror:
        spot, strike = strike, spot
    with pytest.raises(ValueError, match="numeric domain.*normal tail"):
        analytic_greeks(spot, strike, 1, 0, 0.4, kind)
