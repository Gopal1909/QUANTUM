import json
from pathlib import Path

import pytest

from quantum.data import CSVProvider, ParquetProvider, generate_synthetic
from quantum.data.models import SplitAction


@pytest.mark.parametrize(
    "text", ["1704189600000.000001", "1704189600.000001", " 1704189600 ", "1.7041896e9"]
)
@pytest.mark.parametrize("field", ["effective_at", "known_at"])
@pytest.mark.parametrize("json_input", [False, True])
def test_action_numeric_strings_are_not_implicit_epoch_inputs(text, field, json_input):
    fields = dict(
        instrument="NSE:SYNTH_A",
        ratio=2,
        effective_at="2024-01-02T15:30:00+05:30",
        known_at="2024-01-02T15:30:00+05:30",
    )
    fields[field] = text
    with pytest.raises(ValueError, match="ISO|aware|precision"):
        if json_input:
            SplitAction.model_validate_json(json.dumps(fields))
        else:
            SplitAction.model_validate(fields)


@pytest.mark.parametrize(
    "path",
    [
        "http://127.0.0.1:9/test",
        "./https://example.invalid/data",
        "./http:/example.invalid/data",
        "file:///D:/data.csv",
        r"\\server\share\data.csv",
        Path("https://example.invalid/data"),
    ],
)
def test_labeled_provider_probe_blocks_nonlocal_before_pandas(path, monkeypatch):
    import pandas as pd

    batch = generate_synthetic(periods=3)

    def called_reader(*args, **kwargs):
        pytest.fail(f"Nonlocal input reached pandas: source={str(path)!r}, reader_arg={args!r}")

    monkeypatch.setattr(pd, "read_csv", called_reader)
    monkeypatch.setattr(pd, "read_parquet", called_reader)
    for provider in [CSVProvider, ParquetProvider]:
        with pytest.raises(ValueError, match="local filesystem"):
            provider(path, batch.provenance).load()
