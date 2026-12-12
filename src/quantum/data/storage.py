"""Local immutable Parquet versions with a DuckDB discovery catalogue."""

import hashlib
import io
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pandas as pd

from .models import BAR_COLUMNS, DataBatch, Provenance
from .quality import validate_bars
from .time import aware_timestamp


def _json(value) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def _identity(batch: DataBatch) -> str:
    rows = []
    for row in batch.frame.loc[:, BAR_COLUMNS].itertuples(index=False, name=None):
        rows.append(
            [
                row[0],
                row[1].isoformat(),
                row[2].isoformat(),
                *(value.item() if hasattr(value, "item") else value for value in row[3:7]),
                int(row[7]),
            ]
        )
    return (
        "v1_"
        + hashlib.sha256(
            _json(
                {
                    "schema_version": 1,
                    "provenance": batch.provenance.model_dump(mode="json"),
                    "rows": rows,
                }
            )
        ).hexdigest()
    )


class DatasetStore:
    """Single-writer local store; files are immutable through this API.

    Version publication uses a same-filesystem staged directory rename, followed
    by a parameterized DuckDB catalogue insert and verified readback. A hard
    process/power failure between rename and catalogue commit can leave an
    unlisted orphan; reads never accept uncatalogued versions or repair hashes.
    This is not a multi-process transaction manager or hostile-filesystem sandbox.
    """

    def __init__(self, root: str | Path):
        self.root = Path(root)
        (self.root / "versions").mkdir(parents=True, exist_ok=True)
        self.catalogue = self.root / "catalogue.duckdb"
        with duckdb.connect(str(self.catalogue)) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS datasets (version VARCHAR PRIMARY KEY, row_count BIGINT, data_sha256 VARCHAR, manifest_sha256 VARCHAR, provenance_json VARCHAR)"
            )

    def write(self, batch: DataBatch) -> str:
        batch = DataBatch(batch.frame.copy(deep=True), batch.provenance)
        report = validate_bars(batch)
        if not report.valid:
            raise ValueError(f"invalid batch: {report.errors}")
        version = _identity(batch)
        directory = self.root / "versions" / version
        if directory.exists():
            self.read(version)
            return version
        with TemporaryDirectory(prefix=".staging-", dir=self.root) as temporary:
            staging = Path(temporary)
            path = staging / "bars.parquet"
            batch.frame.to_parquet(path, index=False)
            with path.open("r+b") as file:
                os.fsync(file.fileno())
            restored = DataBatch(pd.read_parquet(path), batch.provenance)
            if not validate_bars(restored).valid or _identity(restored) != version:
                raise ValueError("Parquet readback content identity integrity failure")
            data_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
            provenance = batch.provenance.model_dump(mode="json")
            manifest = {
                "schema_version": 1,
                "version": version,
                "row_count": len(batch.frame),
                "data_sha256": data_sha256,
                "provenance": provenance,
            }
            manifest_bytes = _json(manifest)
            with (staging / "manifest.json").open("xb") as file:
                file.write(manifest_bytes)
                file.flush()
                os.fsync(file.fileno())
            if (staging / "manifest.json").read_bytes() != manifest_bytes:
                raise ValueError("manifest readback integrity failure")
            published = False
            try:
                staging.rename(directory)
                published = True
                with duckdb.connect(str(self.catalogue)) as connection:
                    connection.execute(
                        "INSERT INTO datasets VALUES (?, ?, ?, ?, ?)",
                        [
                            version,
                            len(batch.frame),
                            data_sha256,
                            hashlib.sha256(manifest_bytes).hexdigest(),
                            _json(provenance).decode("utf-8"),
                        ],
                    )
            except BaseException:
                if published:
                    shutil.rmtree(directory)
                raise
        self.read(version)
        return version

    def read(self, version: str, as_of: datetime | str | None = None) -> DataBatch:
        """Verify the entire immutable version, then filter event AND knowledge time."""
        cutoff = aware_timestamp(as_of, "as_of") if as_of is not None else None
        if not isinstance(version, str) or not re.fullmatch(r"v1_[0-9a-f]{64}", version):
            raise ValueError("invalid dataset version format")
        with duckdb.connect(str(self.catalogue)) as connection:
            record = connection.execute(
                "SELECT row_count, data_sha256, manifest_sha256, provenance_json FROM datasets WHERE version = ?",
                [version],
            ).fetchone()
        if record is None:
            raise FileNotFoundError(f"unknown dataset version: {version}")
        directory = self.root / "versions" / version
        manifest_bytes = (directory / "manifest.json").read_bytes()
        data_bytes = (directory / "bars.parquet").read_bytes()
        if hashlib.sha256(manifest_bytes).hexdigest() != record[2]:
            raise ValueError("manifest hash integrity failure")
        if hashlib.sha256(data_bytes).hexdigest() != record[1]:
            raise ValueError("Parquet hash integrity failure")
        manifest = json.loads(manifest_bytes)
        if (
            manifest.get("version") != version
            or manifest.get("schema_version") != 1
            or manifest.get("row_count") != record[0]
            or manifest.get("data_sha256") != record[1]
            or manifest.get("provenance") != json.loads(record[3])
        ):
            raise ValueError("manifest/catalogue integrity failure")
        batch = DataBatch(
            pd.read_parquet(io.BytesIO(data_bytes)),
            Provenance.model_validate(manifest["provenance"]),
        )
        if (
            len(batch.frame) != record[0]
            or not validate_bars(batch).valid
            or _identity(batch) != version
        ):
            raise ValueError("dataset content identity integrity failure")
        if cutoff is not None:
            for action in batch.provenance.actions:
                if aware_timestamp(action.known_at, "action.known_at") > cutoff:
                    raise ValueError("adjustment action unknown as_of; read raw version instead")
                if aware_timestamp(action.effective_at, "action.effective_at") > cutoff:
                    raise ValueError(
                        "adjustment action not effective as_of; read raw version instead"
                    )
            frame = batch.frame
            frame = (
                frame.loc[(frame.timestamp <= cutoff) & (frame.available_at <= cutoff)]
                .copy()
                .reset_index(drop=True)
            )
            batch = DataBatch(frame, batch.provenance)
        return batch

    def list_versions(self) -> list[dict]:
        with duckdb.connect(str(self.catalogue)) as connection:
            rows = connection.execute(
                "SELECT version, row_count, data_sha256, provenance_json FROM datasets ORDER BY version"
            ).fetchall()
        return [
            {
                "version": version,
                "row_count": count,
                "data_sha256": digest,
                "provenance": json.loads(provenance),
            }
            for version, count, digest, provenance in rows
        ]
