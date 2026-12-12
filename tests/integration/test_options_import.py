from datetime import timedelta

import pandas as pd
import pytest

from quantum.data.models import Provenance
from tests.unit.test_options_contracts import T, contract_fields


def rows():
    return [
        contract_fields()
        | dict(
            spot="100",
            bid="4.95",
            ask="5.05",
            last="5",
            volume=10,
            open_interest=20,
            implied_volatility=0.2,
            exchange_timestamp=T,
            receive_timestamp=T,
        )
    ]


def test_csv_parquet_import_roundtrip_and_content_version(tmp_path):
    from quantum.research.options.providers import OptionCSVProvider, OptionParquetProvider

    prov = Provenance(source="fixture", license="test", retrieved_at=T, synthetic=True)
    frame = pd.DataFrame(rows())
    csv = tmp_path / "quotes.csv"
    pq = tmp_path / "quotes.parquet"
    frame.to_csv(csv, index=False)
    frame.to_parquet(pq, index=False)
    a = OptionCSVProvider(csv, prov).load()
    b = OptionParquetProvider(pq, prov).load()
    assert a.observations == b.observations
    assert a.dataset_version == b.dataset_version
    assert a.synthetic is True
    assert a.as_of(T).observations == a.observations
    assert not a.as_of(T - timedelta(seconds=1)).observations
    with pytest.raises(ValueError, match="local"):
        OptionCSVProvider("https://invalid/quotes.csv", prov).load()


def test_import_rejects_duplicates_and_conflicting_contract_specs(tmp_path):
    from quantum.research.options.providers import OptionCSVProvider

    prov = Provenance(source="fixture", license="test", retrieved_at=T, synthetic=True)
    frame = pd.DataFrame(rows() * 2)
    p = tmp_path / "bad.csv"
    frame.to_csv(p, index=False)
    with pytest.raises(ValueError, match="duplicate"):
        OptionCSVProvider(p, prov).load()
    changed = rows()[0] | {
        "strike": "101",
        "exchange_timestamp": T + timedelta(seconds=1),
        "receive_timestamp": T + timedelta(seconds=1),
    }
    pd.DataFrame([rows()[0], changed]).to_csv(p, index=False)
    with pytest.raises(ValueError, match="specification"):
        OptionCSVProvider(p, prov).load()
