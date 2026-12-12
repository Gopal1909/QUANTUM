"""Strict application configuration; live execution is intentionally not representable."""

import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class OperatingMode(StrEnum):
    RESEARCH = "RESEARCH"
    BACKTEST = "BACKTEST"
    PAPER = "PAPER"


class QuantumConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    mode: OperatingMode = OperatingMode.RESEARCH
    timezone: Literal["Asia/Kolkata"] = "Asia/Kolkata"
    initial_cash: float = Field(default=1_000_000.0, gt=0)
    data_root: Path = Path("data/processed")
    artifact_root: Path = Path("artifacts")
    random_seed: int = Field(default=42, ge=0)


def load_config(path: str | Path) -> QuantumConfig:
    with Path(path).open("rb") as handle:
        return QuantumConfig.model_validate(tomllib.load(handle))
