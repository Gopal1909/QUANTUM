from decimal import localcontext

from quantum.data.models import Provenance
from quantum.research.options.models import OptionContract, OptionObservation
from quantum.research.options.providers import OptionDataset
from tests.unit.test_options_contracts import T, contract_fields


def dataset(spot):
    provenance = Provenance(source="fixture", license="test", retrieved_at=T, synthetic=True)
    quote = OptionObservation(
        contract=OptionContract(**contract_fields()),
        spot=spot,
        bid="1",
        ask="1.05",
        exchange_timestamp=T,
        receive_timestamp=T,
        provenance=provenance,
    )
    return OptionDataset((quote,), provenance)


def test_dataset_identity_is_lossless_and_independent_of_decimal_context():
    a = dataset("100.0000000000000000000000000001")
    b = dataset("100.0000000000000000000000000002")
    assert a.dataset_version != b.dataset_version
    original = a.dataset_version
    c, d = dataset("100"), dataset("101")
    with localcontext() as context:
        context.prec = 2
        assert a.dataset_version == original
        assert c.dataset_version != d.dataset_version
    assert dataset("100.0").dataset_version == dataset("1E+2").dataset_version
