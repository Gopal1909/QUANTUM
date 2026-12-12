import pandas as pd
import pytest


@pytest.mark.parametrize(
    "extension,provider_name", [("csv", "CSVProvider"), ("parquet", "ParquetProvider")]
)
def test_file_provider_converts_aware_instants_to_market_timezone(
    tmp_path, extension, provider_name
):
    import quantum.data as data

    batch = data.generate_synthetic(periods=3)
    frame = batch.frame.copy()
    for column in ("timestamp", "available_at"):
        frame[column] = frame[column].dt.tz_convert("UTC")
    path = tmp_path / f"bars.{extension}"
    if extension == "csv":
        frame.to_csv(path, index=False)
    else:
        frame.to_parquet(path, index=False)
    provider = getattr(data, provider_name)(path, batch.provenance)
    assert isinstance(provider, data.MarketDataProvider)
    loaded = provider.load()
    pd.testing.assert_frame_equal(loaded.frame, batch.frame, check_exact=False)
    assert loaded.provenance == batch.provenance
    assert data.validate_bars(loaded).valid


@pytest.mark.parametrize(
    "provider_name,extension", [("CSVProvider", "csv"), ("ParquetProvider", "parquet")]
)
def test_file_provider_requires_explicit_timezone_for_naive_values(
    tmp_path, provider_name, extension
):
    import quantum.data as data

    batch = data.generate_synthetic(periods=2)
    frame = batch.frame.copy()
    for column in ("timestamp", "available_at"):
        frame[column] = frame[column].dt.tz_localize(None)
    path = tmp_path / f"naive.{extension}"
    if extension == "csv":
        frame.to_csv(path, index=False)
    else:
        frame.to_parquet(path, index=False)
    provider_type = getattr(data, provider_name)
    with pytest.raises(ValueError, match="naive|timezone"):
        provider_type(path, batch.provenance).load()
    loaded = provider_type(path, batch.provenance, source_timezone="Asia/Kolkata").load()
    pd.testing.assert_frame_equal(loaded.frame, batch.frame, check_exact=False)


def test_provider_does_not_sort_dedupe_fill_or_drop_invalid_schema(tmp_path):
    from quantum.data import CSVProvider, generate_synthetic, validate_bars

    batch = generate_synthetic(periods=3)
    frame = pd.concat(
        [batch.frame.iloc[[2]], batch.frame.iloc[[0]], batch.frame.iloc[[0]]], ignore_index=True
    )
    frame["unknown"] = "keep"
    frame.to_csv(tmp_path / "bad.csv", index=False)
    loaded = CSVProvider(tmp_path / "bad.csv", batch.provenance).load()
    assert len(loaded.frame) == 3
    assert loaded.frame.timestamp.iloc[0] > loaded.frame.timestamp.iloc[1]
    assert loaded.frame.timestamp.iloc[1] == loaded.frame.timestamp.iloc[2]
    assert "unknown" in loaded.frame
    assert not validate_bars(loaded).valid


@pytest.mark.parametrize("bad", ["not-a-date", "", None])
def test_provider_rejects_uninterpretable_timestamp(tmp_path, bad):
    from quantum.data import CSVProvider, generate_synthetic

    batch = generate_synthetic(periods=2)
    frame = batch.frame.copy()
    frame["timestamp"] = bad
    frame.to_csv(tmp_path / "bad-time.csv", index=False)
    with pytest.raises(ValueError, match="timestamp|missing"):
        CSVProvider(tmp_path / "bad-time.csv", batch.provenance).load()


@pytest.mark.parametrize("value", [1704067200, 1704067200.5, True])
def test_provider_rejects_numeric_time_without_an_explicit_epoch_unit(tmp_path, value):
    from quantum.data import CSVProvider, generate_synthetic

    batch = generate_synthetic(periods=2)
    frame = batch.frame.assign(timestamp=value)
    frame.to_csv(tmp_path / "epoch.csv", index=False)
    with pytest.raises(ValueError, match="timestamp|epoch"):
        CSVProvider(tmp_path / "epoch.csv", batch.provenance, source_timezone="UTC").load()


def test_provider_reports_missing_schema_and_unknown_timezone(tmp_path):
    from quantum.data import CSVProvider, generate_synthetic, validate_bars

    batch = generate_synthetic(periods=2)
    path = tmp_path / "missing.csv"
    batch.frame.drop(columns="available_at").to_csv(path, index=False)
    loaded = CSVProvider(path, batch.provenance).load()
    assert "available_at" not in loaded.frame
    assert not validate_bars(loaded).valid
    with pytest.raises(ValueError, match="source_timezone"):
        CSVProvider(path, batch.provenance, source_timezone="Imaginary/Place").load()


def test_provider_rejects_ambiguous_dst_instead_of_guessing(tmp_path):
    from quantum.data import CSVProvider, generate_synthetic

    batch = generate_synthetic(periods=2)
    frame = batch.frame.assign(timestamp="2024-11-03 01:30:00", available_at="2024-11-03 01:30:00")
    frame.to_csv(tmp_path / "ambiguous.csv", index=False)
    with pytest.raises(ValueError, match="ambiguous|timezone|timestamp"):
        CSVProvider(
            tmp_path / "ambiguous.csv", batch.provenance, source_timezone="America/New_York"
        ).load()
