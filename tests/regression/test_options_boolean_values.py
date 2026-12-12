import pytest

from quantum.data.models import Provenance
from quantum.research.options.models import OptionContract, OptionObservation
from tests.unit.test_options_contracts import T, contract_fields


@pytest.mark.parametrize("field", ["implied_volatility", "spot", "bid", "ask", "last"])
def test_boolean_is_not_an_option_financial_value(field):
    fields = dict(
        contract=OptionContract(**contract_fields()),
        spot="100",
        bid="1",
        ask="1.05",
        last="1",
        implied_volatility=0.2,
        exchange_timestamp=T,
        receive_timestamp=T,
        provenance=Provenance(source="fixture", license="test", retrieved_at=T, synthetic=True),
    )
    with pytest.raises(ValueError):
        OptionObservation(**(fields | {field: True}))
