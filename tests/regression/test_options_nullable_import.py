import pandas as pd

from quantum.data.models import Provenance
from quantum.research.options.providers import OptionCSVProvider, OptionParquetProvider
from tests.integration.test_options_import import rows
from tests.unit.test_options_contracts import T


def test_nullable_integral_quantities_roundtrip_csv_parquet(tmp_path):
    second = rows()[0] | {"contract_id": "NSE:SYNTH_OTHER", "volume": None, "open_interest": None}
    frame = pd.DataFrame([rows()[0], second])
    csv, pq = tmp_path / "nullable.csv", tmp_path / "nullable.parquet"
    frame.to_csv(csv, index=False)
    frame.to_parquet(pq, index=False)
    provenance = Provenance(source="fixture", license="test", retrieved_at=T, synthetic=True)
    a = OptionCSVProvider(csv, provenance).load()
    b = OptionParquetProvider(pq, provenance).load()
    assert a.observations == b.observations
    assert a.dataset_version == b.dataset_version
    assert [o.volume for o in a.observations] == [10, None]
