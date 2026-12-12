"""Options pricing, Greeks, and volatility surface routes."""

from fastapi import APIRouter
from pydantic import BaseModel

from quantum.research.options.greeks import analytic_greeks
from quantum.research.options.pricing import bsm_price

router = APIRouter(prefix="/options", tags=["Options Analytics"])


class PricingRequest(BaseModel):
    spot: float = 100.0
    strike: float = 100.0
    time_to_maturity: float = 0.25
    rate: float = 0.05
    volatility: float = 0.20
    is_call: bool = True


@router.post("/price")
def calculate_price_and_greeks(req: PricingRequest):
    cp = "CALL" if req.is_call else "PUT"
    price = bsm_price(req.spot, req.strike, req.time_to_maturity, req.rate, req.volatility, cp)
    greeks = analytic_greeks(
        req.spot, req.strike, req.time_to_maturity, req.rate, req.volatility, cp
    )
    return {
        "spot": req.spot,
        "strike": req.strike,
        "option_type": cp,
        "theoretical_price": price,
        "greeks": greeks,
    }


@router.get("/surface")
def get_sample_volatility_surface():
    strikes = [90, 95, 100, 105, 110]
    maturities = [0.08, 0.16, 0.25, 0.50]
    grid = []
    for t in maturities:
        row = []
        for k in strikes:
            moneyness = k / 100.0
            iv = 0.20 + 0.15 * ((moneyness - 1.0) ** 2) - 0.02 * (moneyness - 1.0)
            row.append(round(iv, 4))
        grid.append({"maturity": t, "ivs": row})
    return {"strikes": strikes, "maturities": maturities, "surface": grid}
