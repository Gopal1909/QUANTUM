"""Independent-review regressions for offline, exact-numeric and PIT data seams."""

import json
from pathlib import Path

import pandas as pd
import pytest

from quantum.data import (
    CSVProvider,
    DataBatch,
    DatasetStore,
    ParquetProvider,
    apply_split,
    generate_synthetic,
    validate_bars,
)


@pytest.mark.parametrize(
    "provider,reader", [(CSVProvider, "read_csv"), (ParquetProvider, "read_parquet")]
)
@pytest.mark.parametrize(
    "path",
    [
        "http://127.0.0.1:9/bars",
        "https://example.invalid/bars",
        "http:malformed",
        "https:///missing-host",
        "file:///C:/bars",
        "file:/C:/bars",
        "s3://bucket/bars",
        "ftp://example.invalid/bars",
        "HTTP://example.invalid/bars",
        " https://example.invalid/bars",
        "//server/share/bars",
        r"\\server\share\bars",
        r"\\?\UNC\server\share\bars",
        Path("http://example.invalid/bars"),
        Path("//server/share/bars"),
    ],
)
def test_offline_providers_reject_nonlocal_inputs_before_pandas(
    monkeypatch, provider, reader, path
):
    batch = generate_synthetic(periods=3)

    def unexpected_reader(*args, **kwargs):
        pytest.fail("nonlocal input reached pandas reader")

    monkeypatch.setattr(pd, reader, unexpected_reader)
    with pytest.raises(ValueError, match="local filesystem"):
        provider(path, batch.provenance).load()


@pytest.mark.parametrize("provider,extension", [(CSVProvider, "csv"), (ParquetProvider, "parquet")])
@pytest.mark.parametrize("kind", ["absolute_str", "absolute_path", "relative_str", "relative_path"])
def test_offline_providers_roundtrip_local_files(tmp_path, monkeypatch, provider, extension, kind):
    batch = generate_synthetic(periods=3)
    file = tmp_path / f"bars.{extension}"
    if extension == "csv":
        batch.frame.to_csv(file, index=False)
    else:
        batch.frame.to_parquet(file, index=False)
    monkeypatch.chdir(tmp_path)
    path = file if kind.startswith("absolute") else Path(file.name)
    if kind.endswith("str"):
        path = str(path)
    loaded = provider(path, batch.provenance).load()
    pd.testing.assert_frame_equal(loaded.frame, batch.frame, check_exact=False)
    assert loaded.provenance == batch.provenance
    assert validate_bars(loaded).valid


@pytest.mark.parametrize("dtype", ["float64", "int64", "Int64", "Float64"])
def test_split_preserves_exact_int64_volumes_through_store(tmp_path, dtype):
    raw = generate_synthetic(periods=3)
    volume = 2**52 + 1
    raw = DataBatch(
        raw.frame.assign(volume=pd.Series([volume] * len(raw.frame), dtype=dtype)), raw.provenance
    )
    before = raw.frame.copy(deep=True)
    effective = raw.frame.timestamp.iloc[1]
    adjusted = apply_split(raw, "NSE:SYNTH_A", effective, 3, effective, effective)
    expected = [volume * 3] + [volume] * (len(raw.frame) - 1)
    assert adjusted.frame.volume.tolist() == expected
    assert adjusted.frame.volume.dtype == "int64"
    pd.testing.assert_frame_equal(raw.frame, before)
    store = DatasetStore(tmp_path)
    restored = store.read(store.write(adjusted))
    assert restored.frame.volume.tolist() == expected
    assert restored.frame.volume.dtype == "int64"
    pd.testing.assert_frame_equal(restored.frame, adjusted.frame)


@pytest.mark.parametrize("where", ["adjusted", "future", "other_instrument"])
@pytest.mark.parametrize("bad_volume", [float(2**63), 2**63])
def test_split_refuses_out_of_int64_input_volumes_without_mutation(where, bad_volume):
    raw = generate_synthetic(periods=3)
    values = [2] * len(raw.frame)
    values[{"adjusted": 0, "future": 2, "other_instrument": 3}[where]] = bad_volume
    dtype = "float64" if isinstance(bad_volume, float) else "uint64"
    raw = DataBatch(raw.frame.assign(volume=pd.Series(values, dtype=dtype)), raw.provenance)
    before = raw.frame.copy(deep=True)
    effective = raw.frame.timestamp.iloc[1]
    with pytest.raises(ValueError, match="volume.*int64"):
        apply_split(raw, "NSE:SYNTH_A", effective, 0.5, effective, effective)
    pd.testing.assert_frame_equal(raw.frame, before)


def _mixed_ohlc_batch(bound, nullable, invalid=True):
    raw = generate_synthetic(symbols=("NSE:SYNTH_A",), periods=3)
    large = 2**53
    if bound == "high":
        values = dict(open=large, high=large, low=float(large - 2), close=large + int(invalid))
    else:
        values = dict(open=large, high=float(large + 2), low=large + int(invalid), close=large)
    frame = raw.frame.assign(**values)
    if nullable:
        for column, value in values.items():
            frame[column] = frame[column].astype("Float64" if isinstance(value, float) else "Int64")
    return DataBatch(frame, raw.provenance)


@pytest.mark.parametrize("bound", ["high", "low"])
@pytest.mark.parametrize("nullable", [False, True])
@pytest.mark.parametrize("invalid", [False, True])
def test_ohlc_bounds_compare_large_mixed_scalars_exactly(bound, nullable, invalid):
    batch = _mixed_ohlc_batch(bound, nullable, invalid)
    before = batch.frame.copy(deep=True)
    report = validate_bars(batch)
    assert report.valid is not invalid
    assert ("invalid OHLC bounds" in report.errors) is invalid
    pd.testing.assert_frame_equal(batch.frame, before)


@pytest.mark.parametrize("bound", ["high", "low"])
@pytest.mark.parametrize("nullable", [False, True])
def test_store_rejects_invalid_large_mixed_ohlc_before_publication(tmp_path, bound, nullable):
    store = DatasetStore(tmp_path)
    with pytest.raises(ValueError, match="invalid OHLC bounds"):
        store.write(_mixed_ohlc_batch(bound, nullable))
    assert store.list_versions() == []
    assert list((tmp_path / "versions").iterdir()) == []


@pytest.mark.parametrize("field", ["effective_at", "known_at"])
@pytest.mark.parametrize("kind", ["timestamp", "iso", "subnanosecond_iso"])
def test_split_rejects_submicrosecond_action_before_publication(tmp_path, field, kind):
    raw = generate_synthetic(symbols=("NSE:SYNTH_A",), periods=3)
    before = raw.frame.copy(deep=True)
    base = raw.frame.timestamp.iloc[1]
    instant = base + pd.Timedelta(nanoseconds=1)
    value = instant if kind == "timestamp" else instant.isoformat()
    if kind == "subnanosecond_iso":
        value = base.isoformat().replace("+05:30", ".0000000001+05:30")
    arguments = dict(effective_at=base, known_at=base, as_of=instant)
    arguments[field] = value
    store = DatasetStore(tmp_path)
    with pytest.raises(ValueError, match="microsecond"):
        store.write(apply_split(raw, "NSE:SYNTH_A", ratio=2, **arguments))
    pd.testing.assert_frame_equal(raw.frame, before)
    assert store.list_versions() == []
    assert list((tmp_path / "versions").iterdir()) == []


@pytest.mark.parametrize("field", ["effective_at", "known_at"])
@pytest.mark.parametrize(
    "kind", ["python_timestamp", "python_iso", "json_iso", "json_subnanosecond"]
)
def test_split_action_model_rejects_precision_loss_before_pydantic_conversion(field, kind):
    from quantum.data.models import SplitAction

    base = pd.Timestamp("2024-01-02T15:30:00+05:30")
    instant = base + pd.Timedelta(nanoseconds=1)
    values = dict(
        instrument="NSE:SYNTH_A", effective_at=base.isoformat(), known_at=base.isoformat(), ratio=2
    )
    value = instant if kind == "python_timestamp" else instant.isoformat()
    if kind == "json_subnanosecond":
        value = base.isoformat().replace("+05:30", ".0000000001+05:30")
    values[field] = value
    with pytest.raises(ValueError, match="microsecond"):
        if kind.startswith("json"):
            SplitAction.model_validate_json(json.dumps(values))
        else:
            SplitAction.model_validate(values)


@pytest.mark.parametrize("field", ["effective_at", "known_at"])
@pytest.mark.parametrize("zero_padding", [False, True])
def test_microsecond_action_roundtrip_retains_lineage_and_causal_gate(
    tmp_path, field, zero_padding
):
    raw = generate_synthetic(symbols=("NSE:SYNTH_A",), periods=3)
    base = raw.frame.timestamp.iloc[1]
    instant = base + pd.Timedelta(microseconds=123456)
    value = instant.isoformat()
    if zero_padding:
        value = value.replace(".123456", ".123456000000")
    arguments = dict(effective_at=base, known_at=base, as_of=instant + pd.Timedelta(nanoseconds=1))
    arguments[field] = value
    adjusted = apply_split(raw, "NSE:SYNTH_A", ratio=2, **arguments)
    action = adjusted.provenance.actions[0]
    assert pd.Timestamp(getattr(action, field)) == instant
    assert adjusted.frame.available_at.iloc[0] == instant
    store = DatasetStore(tmp_path)
    version = store.write(adjusted)
    restored = store.read(version)
    assert pd.Timestamp(getattr(restored.provenance.actions[0], field)) == instant
    with pytest.raises(ValueError, match="action.*unknown|action.*effective"):
        store.read(version, as_of=instant - pd.Timedelta(nanoseconds=1))
    causal = store.read(version, as_of=instant)
    assert len(causal.frame) == 2
    assert (causal.frame.available_at <= instant).all()


@pytest.mark.parametrize("field", ["effective_at", "known_at"])
def test_split_action_model_refuses_implicit_numeric_epoch_conversion(field):
    from quantum.data.models import SplitAction

    values = dict(
        instrument="NSE:SYNTH_A",
        effective_at="2024-01-02T15:30:00+05:30",
        known_at="2024-01-02T15:30:00+05:30",
        ratio=2,
    )
    values[field] = 1704189600.0000002
    with pytest.raises(ValueError, match="microsecond|aware"):
        SplitAction.model_validate(values)


def test_raw_nanosecond_observation_and_cutoff_roundtrip_are_unchanged(tmp_path):
    raw = generate_synthetic(symbols=("NSE:SYNTH_A",), periods=3)
    shift = pd.Timedelta(nanoseconds=1)
    raw = DataBatch(
        raw.frame.assign(
            timestamp=raw.frame.timestamp + shift, available_at=raw.frame.available_at + shift
        ),
        raw.provenance,
    )
    store = DatasetStore(tmp_path)
    version = store.write(raw)
    cutoff = raw.frame.timestamp.iloc[1]
    pd.testing.assert_frame_equal(store.read(version).frame, raw.frame)
    assert len(store.read(version, as_of=cutoff).frame) == 2
    assert len(store.read(version, as_of=cutoff - shift).frame) == 1


@pytest.mark.parametrize("field", ["effective_at", "known_at"])
def test_split_action_model_accepts_zero_padded_microseconds(field):
    from quantum.data.models import SplitAction

    values = dict(
        instrument="NSE:SYNTH_A",
        effective_at="2024-01-02T15:30:00+05:30",
        known_at="2024-01-02T15:30:00+05:30",
        ratio=2,
    )
    values[field] = "2024-01-02T15:30:00.123456000000+05:30"
    action = SplitAction.model_validate_json(json.dumps(values))
    assert pd.Timestamp(getattr(action, field)) == pd.Timestamp("2024-01-02T15:30:00.123456+05:30")


@pytest.mark.parametrize(
    "provider,reader", [(CSVProvider, "read_csv"), (ParquetProvider, "read_parquet")]
)
@pytest.mark.parametrize("path", ["./http://example.invalid/bars", "./file://server/share/bars"])
def test_offline_provider_checks_normalized_path_before_pandas(monkeypatch, provider, reader, path):
    def unexpected_reader(*args, **kwargs):
        pytest.fail("normalized URL reached pandas reader")

    monkeypatch.setattr(pd, reader, unexpected_reader)
    with pytest.raises(ValueError, match="local filesystem"):
        provider(path, generate_synthetic(periods=3).provenance).load()


@pytest.mark.parametrize("overflow", [False, True])
def test_split_int64_volume_boundary_is_exact_or_refused_before_publication(tmp_path, overflow):
    raw = generate_synthetic(periods=3)
    maximum = 2**63 - 1
    values = [maximum if overflow else 2] + [maximum] * (len(raw.frame) - 1)
    raw = DataBatch(raw.frame.assign(volume=pd.Series(values, dtype="int64")), raw.provenance)
    before = raw.frame.copy(deep=True)
    effective = raw.frame.timestamp.iloc[1]
    store = DatasetStore(tmp_path)
    if overflow:
        with pytest.raises(ValueError, match="adjusted volume.*int64"):
            store.write(apply_split(raw, "NSE:SYNTH_A", effective, 2, effective, effective))
        assert store.list_versions() == []
        assert list((tmp_path / "versions").iterdir()) == []
    else:
        adjusted = apply_split(raw, "NSE:SYNTH_A", effective, 2, effective, effective)
        restored = store.read(store.write(adjusted))
        assert restored.frame.volume.tolist() == [4] + values[1:]
        assert restored.frame.volume.dtype == "int64"
    pd.testing.assert_frame_equal(raw.frame, before)
