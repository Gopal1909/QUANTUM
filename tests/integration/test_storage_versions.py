import json
import re

import duckdb
import pandas as pd
import pytest


def test_store_roundtrips_parquet_provenance_and_catalogue_immutably(tmp_path):
    from quantum.data import DatasetStore, generate_synthetic

    batch = generate_synthetic(periods=4)
    store = DatasetStore(tmp_path / "store")
    version = store.write(batch)
    assert re.fullmatch(r"v1_[0-9a-f]{64}", version)
    assert store.write(batch) == version
    restored = DatasetStore(tmp_path / "store").read(version)
    pd.testing.assert_frame_equal(restored.frame, batch.frame)
    assert restored.provenance == batch.provenance
    listing = store.list_versions()
    assert len(listing) == 1
    assert listing[0]["version"] == version
    assert listing[0]["row_count"] == 8
    assert listing[0]["provenance"] == batch.provenance.model_dump(mode="json")
    directory = tmp_path / "store" / "versions" / version
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] == version
    assert len(manifest["data_sha256"]) == 64
    with duckdb.connect(str(tmp_path / "store" / "catalogue.duckdb")) as connection:
        assert connection.execute("SELECT COUNT(*) FROM datasets").fetchone()[0] == 1
    before = (directory / "bars.parquet").read_bytes()
    restored.frame.loc[0, "close"] += 0.01
    assert (directory / "bars.parquet").read_bytes() == before
    pd.testing.assert_frame_equal(store.read(version).frame, batch.frame)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda f: pd.concat([f, f.iloc[[0]]], ignore_index=True),
        lambda f: f.assign(close=-1.0),
        lambda f: f.assign(unlicensed_extra="bad"),
        lambda f: f.iloc[::-1],
        lambda f: f.assign(timestamp=f.timestamp.dt.tz_localize(None)),
    ],
)
def test_storage_rejects_invalid_batch_without_publishing(tmp_path, mutation):
    from quantum.data import DataBatch, DatasetStore, generate_synthetic

    batch = generate_synthetic(periods=3)
    store = DatasetStore(tmp_path)
    with pytest.raises(ValueError, match="invalid|quality"):
        store.write(DataBatch(mutation(batch.frame), batch.provenance))
    assert store.list_versions() == []
    assert list((tmp_path / "versions").iterdir()) == []


@pytest.mark.parametrize("target", ["bars.parquet", "manifest.json"])
def test_storage_detects_hash_corruption_and_never_overwrites_version(tmp_path, target):
    from quantum.data import DatasetStore, generate_synthetic

    batch = generate_synthetic(periods=3)
    store = DatasetStore(tmp_path)
    version = store.write(batch)
    file = tmp_path / "versions" / version / target
    damaged = file.read_bytes() + b" "
    file.write_bytes(damaged)
    with pytest.raises(ValueError, match="hash|integrity"):
        store.read(version)
    with pytest.raises(ValueError, match="hash|integrity"):
        store.write(batch)
    assert file.read_bytes() == damaged


@pytest.mark.parametrize(
    "version",
    ["../x", "v1_" + "a" * 63, "v1_" + "A" * 64, "'; DROP TABLE datasets;--", "C:/escape", None],
)
def test_storage_rejects_unsafe_or_malformed_versions_before_access(tmp_path, version):
    from quantum.data import DatasetStore

    store = DatasetStore(tmp_path)
    with pytest.raises(ValueError, match="version"):
        store.read(version)
    assert store.list_versions() == []


def test_dataset_identity_includes_provenance_and_preserves_all_versions(tmp_path):
    from quantum.data import DataBatch, DatasetStore, generate_synthetic

    batch = generate_synthetic(periods=3)
    store = DatasetStore(tmp_path)
    first = store.write(batch)
    provenance = batch.provenance.model_copy(
        update={"notes": "Different license/source context ' safely parameterized"}
    )
    second = store.write(DataBatch(batch.frame, provenance))
    assert first != second
    assert len(store.list_versions()) == 2
    assert DatasetStore(tmp_path / "other").write(batch) == first
    assert store.read(first).provenance == batch.provenance
    assert store.read(second).provenance == provenance


def test_failed_parquet_write_publishes_nothing_and_can_be_retried(tmp_path, monkeypatch):
    from quantum.data import DatasetStore, generate_synthetic

    store = DatasetStore(tmp_path)
    batch = generate_synthetic(periods=3)
    original = pd.DataFrame.to_parquet

    def disk_failure(frame, path, **kwargs):
        path.write_bytes(b"partial data")
        raise OSError("simulated disk failure")

    monkeypatch.setattr(pd.DataFrame, "to_parquet", disk_failure)
    with pytest.raises(OSError, match="disk failure"):
        store.write(batch)
    assert store.list_versions() == []
    assert list((tmp_path / "versions").iterdir()) == []
    monkeypatch.setattr(pd.DataFrame, "to_parquet", original)
    assert store.read(store.write(batch)).frame.equals(batch.frame)


def test_store_verifies_parquet_readback_before_publication(tmp_path, monkeypatch):
    from quantum.data import DatasetStore, generate_synthetic

    store = DatasetStore(tmp_path)
    batch = generate_synthetic(periods=3)
    original = pd.DataFrame.to_parquet

    def incorrect_serializer(frame, path, **kwargs):
        changed = frame.copy()
        changed["volume"] += 1
        return original(changed, path, **kwargs)

    monkeypatch.setattr(pd.DataFrame, "to_parquet", incorrect_serializer)
    with pytest.raises(ValueError, match="identity|integrity"):
        store.write(batch)
    assert store.list_versions() == []
    assert list((tmp_path / "versions").iterdir()) == []


def test_content_identity_does_not_collapse_distinct_large_integer_prices(tmp_path):
    from quantum.data import DataBatch, DatasetStore, generate_synthetic

    batch = generate_synthetic(periods=2)
    store = DatasetStore(tmp_path)
    first_frame = batch.frame.assign(open=2**53, high=2**53, low=2**53, close=2**53)
    second_frame = batch.frame.assign(
        open=2**53 + 1, high=2**53 + 1, low=2**53 + 1, close=2**53 + 1
    )
    first = store.write(DataBatch(first_frame, batch.provenance))
    second = store.write(DataBatch(second_frame, batch.provenance))
    assert first != second
    pd.testing.assert_frame_equal(store.read(second).frame, second_frame)


def test_catalogue_failure_rolls_back_published_directory(tmp_path):
    from quantum.data import DatasetStore, generate_synthetic

    store = DatasetStore(tmp_path)
    with duckdb.connect(str(store.catalogue)) as connection:
        connection.execute("DROP TABLE datasets")
        connection.execute(
            "CREATE TABLE datasets (version VARCHAR PRIMARY KEY, row_count BIGINT CHECK(row_count < 0), data_sha256 VARCHAR, manifest_sha256 VARCHAR, provenance_json VARCHAR)"
        )
    with pytest.raises(duckdb.ConstraintException):
        store.write(generate_synthetic(periods=3))
    assert store.list_versions() == []
    assert list((tmp_path / "versions").iterdir()) == []
    assert list(tmp_path.glob(".staging-*")) == []


def test_missing_version_and_manifest_catalogue_disagreement_fail_closed(tmp_path):
    from quantum.data import DatasetStore, generate_synthetic

    store = DatasetStore(tmp_path)
    with pytest.raises(FileNotFoundError, match="unknown dataset version"):
        store.read("v1_" + "0" * 64)
    version = store.write(generate_synthetic(periods=3))
    with duckdb.connect(str(store.catalogue)) as connection:
        connection.execute("UPDATE datasets SET row_count = ? WHERE version = ?", [999, version])
    with pytest.raises(ValueError, match="integrity"):
        store.read(version)
