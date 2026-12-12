import pytest

from quantum.data.models import Provenance
from quantum.research.options.models import OptionContract, OptionObservation
from tests.unit.test_options_contracts import T, contract_fields


def test_observed_contract_pricing_respects_knowledge_and_exercise_style():
    from quantum.research.options.valuation import value_observation

    provenance = Provenance(source="fixture", license="test-only", retrieved_at=T, synthetic=True)
    fields = dict(
        contract=OptionContract(**contract_fields()),
        spot="100",
        bid="1",
        ask="1.05",
        implied_volatility=0.2,
        exchange_timestamp=T,
        receive_timestamp=T,
        provenance=provenance,
    )
    quote = OptionObservation(**fields)
    report = value_observation(quote, T, rate=0.05, max_age_seconds=5)
    assert report["synthetic"] is True
    assert report["observed_mid"] == 1.025
    assert report["model"] == "EUROPEAN_BSM"
    assert report["theoretical_price"] != report["observed_mid"]
    assert report["iv_source"] == "SUPPLIED_UNVERIFIED"
    with pytest.raises(ValueError, match="American|AMERICAN|European"):
        value_observation(
            OptionObservation(
                **(
                    fields
                    | {
                        "contract": OptionContract(
                            **(contract_fields() | {"exercise_style": "AMERICAN"})
                        )
                    }
                )
            ),
            T,
            rate=0.05,
            max_age_seconds=5,
        )
    with pytest.raises(ValueError, match="volatility|IV"):
        value_observation(
            OptionObservation(**(fields | {"implied_volatility": None})),
            T,
            rate=0.05,
            max_age_seconds=5,
        )
    override = value_observation(
        OptionObservation(**(fields | {"implied_volatility": None})),
        T,
        rate=0.05,
        max_age_seconds=5,
        volatility=0.3,
    )
    assert override["iv_source"] == "EXPLICIT_MODEL_ASSUMPTION"
