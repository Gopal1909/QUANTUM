"""Local append-only experiment records; unsuccessful experiments are first-class."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class Experiment(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    strategy_name: str = Field(min_length=1)
    code_version: str = Field(min_length=1)
    code_dirty: bool = Field(strict=True)
    dataset_version: str = Field(pattern=r"^v1_[0-9a-f]{64}$")
    parameters: dict[str, Any]
    start: AwareDatetime
    end: AwareDatetime
    seed: int = Field(ge=0, strict=True)
    costs: dict[str, Any]
    result_class: Literal[
        "SYNTHETIC_SIMULATION", "HISTORICAL_BACKTEST", "OUT_OF_SAMPLE_BACKTEST", "RESEARCH"
    ]
    results: dict[str, Any]
    validation: dict[str, Any]
    notes: str

    @model_validator(mode="after")
    def valid_record(self):
        if self.end < self.start:
            raise ValueError("Experiment end precedes start")
        for value in (self.parameters, self.costs, self.results, self.validation):
            json.dumps(value, allow_nan=False)
        return self


class ExperimentTracker:
    """Single-machine SQLite journal. Not a multi-user access-control system."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS experiments (run_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, status TEXT NOT NULL, error TEXT, payload TEXT NOT NULL)"
            )

    def record(
        self, experiment: Experiment, status: str = "COMPLETED", error: str | None = None
    ) -> str:
        experiment = Experiment.model_validate(experiment.model_dump())
        if status not in {"COMPLETED", "FAILED"}:
            raise ValueError("Unsupported experiment status")
        if status == "FAILED" and not error:
            raise ValueError("Failed experiments require an error description")
        if status == "COMPLETED" and error is not None:
            raise ValueError("Completed experiments cannot carry an error")
        key = uuid4().hex
        now = datetime.now(UTC).isoformat()
        payload = json.dumps(experiment.model_dump(mode="json"), allow_nan=False, sort_keys=True)
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                "INSERT INTO experiments VALUES (?, ?, ?, ?, ?)", (key, now, status, error, payload)
            )
        self.get(key)  # read back exact persisted target before reporting success
        return key

    def get(self, run_id: str) -> dict:
        with sqlite3.connect(self.path) as connection:
            record = connection.execute(
                "SELECT run_id, created_at, status, error, payload FROM experiments WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        if record is None:
            raise KeyError(f"Unknown experiment: {run_id}")
        return {
            "run_id": record[0],
            "created_at": record[1],
            "status": record[2],
            "error": record[3],
            "experiment": json.loads(record[4]),
        }

    def list_runs(self) -> list[dict]:
        with sqlite3.connect(self.path) as connection:
            records = connection.execute(
                "SELECT run_id FROM experiments ORDER BY created_at, run_id"
            ).fetchall()
        return [self.get(record[0]) for record in records]
