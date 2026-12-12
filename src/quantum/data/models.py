"""Immutable source metadata and the public tabular data boundary."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

MARKET_TIMEZONE = "Asia/Kolkata"
BAR_COLUMNS = ("instrument", "timestamp", "available_at", "open", "high", "low", "close", "volume")
INSTRUMENT_PATTERN = r"^[A-Z][A-Z0-9_]*:[A-Z0-9][A-Z0-9_.&-]*$"
InstrumentId = Annotated[str, Field(pattern=INSTRUMENT_PATTERN)]


class InstrumentMetadata(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    instrument: InstrumentId
    name: str = Field(min_length=1)
    tick_size: float = Field(gt=0, allow_inf_nan=False, strict=True)
    lot_size: int = Field(gt=0, strict=True)
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    timezone: str = MARKET_TIMEZONE

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("unknown timezone") from exc
        return value


class _MarketRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    instrument: InstrumentId
    timestamp: AwareDatetime
    available_at: AwareDatetime

    @field_validator("timestamp", "available_at")
    @classmethod
    def market_timezone(cls, value):
        return value.astimezone(ZoneInfo(MARKET_TIMEZONE))

    @model_validator(mode="after")
    def knowledge_not_before_event(self):
        if self.available_at < self.timestamp:
            raise ValueError("available_at precedes timestamp")
        return self


class TradeRecord(_MarketRecord):
    price: float = Field(gt=0, allow_inf_nan=False, strict=True)
    quantity: int = Field(gt=0, strict=True)
    trade_id: str = Field(min_length=1)


class QuoteRecord(_MarketRecord):
    bid_price: float = Field(gt=0, allow_inf_nan=False, strict=True)
    ask_price: float = Field(gt=0, allow_inf_nan=False, strict=True)
    bid_size: int = Field(ge=0, strict=True)
    ask_size: int = Field(ge=0, strict=True)

    @model_validator(mode="after")
    def uncrossed(self):
        if self.bid_price > self.ask_price:
            raise ValueError("crossed quote")
        return self


class BookLevel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    price: float = Field(gt=0, allow_inf_nan=False, strict=True)
    size: int = Field(ge=0, strict=True)


class BookRecord(_MarketRecord):
    bids: tuple[BookLevel, ...] = Field(min_length=1)
    asks: tuple[BookLevel, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def ordered_uncrossed_depth(self):
        if any(a.price <= b.price for a, b in zip(self.bids, self.bids[1:], strict=False)):
            raise ValueError("bids must be strictly descending")
        if any(a.price >= b.price for a, b in zip(self.asks, self.asks[1:], strict=False)):
            raise ValueError("asks must be strictly ascending")
        if self.bids[0].price > self.asks[0].price:
            raise ValueError("crossed book")
        return self


def _require_action_microseconds(value):
    """Refuse precision loss before pandas/Pydantic parse action instants."""
    if not isinstance(value, (str, datetime)):
        raise ValueError(
            "action instants require aware datetime or ISO string at microsecond precision"
        )
    if isinstance(value, str) and re.fullmatch(
        r"\s*[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\s*", value
    ):
        raise ValueError("action instants require explicit aware ISO strings, not numeric epochs")
    if isinstance(value, str) and any(
        any(digit != "0" for digit in fraction[6:]) for fraction in re.findall(r"[.,](\d+)", value)
    ):
        raise ValueError(
            "action instants require microsecond precision; submicroseconds unsupported"
        )
    if isinstance(value, pd.Timestamp) and value.nanosecond:
        raise ValueError(
            "action instants require microsecond precision; submicroseconds unsupported"
        )
    return value


class SplitAction(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    instrument: InstrumentId
    effective_at: AwareDatetime
    ratio: float = Field(gt=0, allow_inf_nan=False, strict=True)
    known_at: AwareDatetime

    @field_validator("effective_at", "known_at", mode="before")
    @classmethod
    def microsecond_precision(cls, value):
        return _require_action_microseconds(value)


class Provenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source: str = Field(min_length=1)
    license: str = Field(min_length=1)
    retrieved_at: AwareDatetime
    synthetic: bool = Field(strict=True)
    notes: str = ""
    price_basis: Literal["raw", "split_adjusted"] = "raw"
    calendar: str | None = None
    actions: tuple[SplitAction, ...] = ()

    @field_validator("source", "license")
    @classmethod
    def nonblank_label(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("source and license cannot be blank")
        return value

    @model_validator(mode="after")
    def consistent_price_basis(self):
        if self.price_basis == "split_adjusted" and not self.actions:
            raise ValueError("adjusted price basis requires action lineage")
        if self.price_basis == "raw" and self.actions:
            raise ValueError("raw price basis cannot include applied actions")
        return self


@dataclass(frozen=True)
class DataBatch:
    """A frame and immutable provenance; operations must copy the mutable frame."""

    frame: pd.DataFrame
    provenance: Provenance
