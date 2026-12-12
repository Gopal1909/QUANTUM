from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from quantum.data.models import Provenance
from quantum.research.options.models import OptionContract, OptionObservation
from quantum.research.options.providers import OptionDataset
from tests.unit.test_options_contracts import contract_fields

NY = ZoneInfo("America/New_York")
EVENT = datetime(2024, 11, 3, 1, 10, tzinfo=NY, fold=1)
CUTOFF = datetime(2024, 11, 3, 1, 50, tzinfo=NY, fold=0)


def quote(event=EVENT, receive=EVENT, expiry=None):
    contract = OptionContract(
        **(contract_fields() | {"expiry": expiry or EVENT + timedelta(days=1)})
    )
    return OptionObservation(
        contract=contract,
        spot="100",
        bid="1",
        ask="1.05",
        exchange_timestamp=event,
        receive_timestamp=receive,
        provenance=Provenance(source="fixture", license="test", retrieved_at=EVENT, synthetic=True),
    )


def test_fold_future_is_not_available_and_expiry_is_absolute():
    observation = quote()
    assert EVENT.astimezone(UTC) > CUTOFF.astimezone(UTC)
    assert not OptionDataset((observation,), observation.provenance).as_of(CUTOFF).observations
    with pytest.raises(ValueError, match="future|available"):
        observation.require_available(CUTOFF, max_age_seconds=3600)
    with pytest.raises(ValueError, match="Expired"):
        quote(expiry=CUTOFF)
    with pytest.raises(ValueError, match="receive"):
        quote(receive=CUTOFF)


def test_fold_elapsed_age_and_distinct_absolute_duplicate_keys():
    early = datetime(2024, 11, 3, 1, 10, tzinfo=NY, fold=0)
    late = datetime(2024, 11, 3, 1, 10, tzinfo=NY, fold=1)
    a, b = quote(early, early), quote(late, late)
    dataset = OptionDataset((a, b), a.provenance)
    assert len(dataset.observations) == 2
    with pytest.raises(ValueError, match="stale"):
        a.require_available(late, max_age_seconds=3599)
    with pytest.raises(ValueError, match="chronology"):
        OptionDataset((b, a), a.provenance)
