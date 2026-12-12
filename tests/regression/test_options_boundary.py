import pytest

from quantum.data.models import Provenance
from quantum.research.options.models import OptionContract, OptionObservation
from tests.unit.test_options_contracts import T, contract_fields


@pytest.mark.parametrize("field", ["expiry", "exchange_timestamp", "receive_timestamp"])
def test_options_refuse_numeric_epochs_and_precision_loss(field):
    c = OptionContract(**contract_fields())
    prov = Provenance(source="fixture", license="test", retrieved_at=T, synthetic=True)
    fields = dict(
        contract=c,
        spot="100",
        bid="1",
        ask="1.05",
        exchange_timestamp=T,
        receive_timestamp=T,
        provenance=prov,
    )
    for bad in (1704189600, "1704189600", "2024-01-02T15:30:00.000000001+05:30"):
        with pytest.raises(ValueError):
            if field == "expiry":
                OptionContract(**(contract_fields() | {field: bad}))
            else:
                OptionObservation(**(fields | {field: bad}))


def test_option_dataset_revalidates_model_copies():
    from quantum.research.options.providers import OptionDataset

    prov = Provenance(source="fixture", license="test", retrieved_at=T, synthetic=False)
    o = OptionObservation(
        contract=OptionContract(**contract_fields()),
        spot="100",
        bid="1",
        ask="1.05",
        exchange_timestamp=T,
        receive_timestamp=T,
        provenance=prov,
    )
    assert OptionDataset((o,), prov).synthetic is False
    with pytest.raises(ValueError):
        OptionDataset((o.model_copy(update={"spot": -1}),), prov)
