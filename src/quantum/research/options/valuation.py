"""Point-in-time bridge from observed contracts to explicitly theoretical BSM."""

from .models import OptionObservation
from .pricing import price_bounds, price_breakdown


def value_observation(
    observation: OptionObservation,
    as_of,
    *,
    rate: float,
    dividend: float = 0.0,
    volatility: float | None = None,
    max_age_seconds: float,
) -> dict:
    observation = OptionObservation.model_validate(observation.model_dump(warnings=False))
    observation.require_available(as_of, max_age_seconds=max_age_seconds)
    contract = observation.contract
    if contract.exercise_style != "EUROPEAN":
        raise ValueError("European BSM cannot value an AMERICAN exercise contract")
    sigma = observation.implied_volatility if volatility is None else volatility
    if sigma is None:
        raise ValueError("Missing IV: explicit model volatility required")
    t = contract.time_to_expiry(as_of)
    args = (float(observation.spot), float(contract.strike), t, rate)
    result = price_breakdown(*args, sigma, contract.option_type, dividend)
    return dict(
        result,
        model="EUROPEAN_BSM",
        result_class="MATHEMATICAL_MODEL",
        synthetic=observation.synthetic,
        provenance=observation.provenance.model_dump(mode="json"),
        contract=contract.model_dump(mode="json"),
        observation_time=observation.exchange_timestamp.isoformat(),
        receive_time=observation.receive_timestamp.isoformat(),
        as_of=as_of.isoformat(),
        observed_mid=float(observation.mid),
        observed_bid=float(observation.bid),
        observed_ask=float(observation.ask),
        iv_source="SUPPLIED_UNVERIFIED" if volatility is None else "EXPLICIT_MODEL_ASSUMPTION",
        volatility=sigma,
        rate=rate,
        dividend=dividend,
        time_years=t,
        day_count="ACT/365F",
        bounds=price_bounds(*args, contract.option_type, dividend),
        limitation="Theoretical continuous-yield BSM value, not an executable quote or arbitrage opportunity",
    )
