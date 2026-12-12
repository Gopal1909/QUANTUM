"""Explicit contract specifications and provenance-bearing point-in-time quotes."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from quantum.data.models import InstrumentId, Provenance, _require_action_microseconds


class OptionContract(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    contract_id: InstrumentId
    underlying: InstrumentId
    option_type: Literal["CALL", "PUT"]
    strike: Decimal = Field(gt=0)
    expiry: AwareDatetime
    exercise_style: Literal["EUROPEAN", "AMERICAN"]
    settlement: Literal["CASH", "PHYSICAL"]
    multiplier: Decimal = Field(gt=0)
    lot_size: int = Field(gt=0, strict=True)
    tick_size: Decimal = Field(gt=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")

    @field_validator("expiry", mode="before")
    @classmethod
    def explicit_time(cls, value):
        return _require_action_microseconds(value)

    @field_validator("expiry")
    @classmethod
    def absolute_expiry(cls, value):
        return value.astimezone(UTC)

    def time_to_expiry(self, as_of: datetime, *, days_per_year: float = 365.0) -> float:
        if not isinstance(as_of, datetime) or as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("as_of must be aware datetime")
        import math

        if (
            isinstance(days_per_year, bool)
            or not math.isfinite(days_per_year)
            or days_per_year <= 0
        ):
            raise ValueError("days_per_year must be positive finite")
        # ACT/365F default, elapsed absolute seconds (not civil wall-clock differences).
        from datetime import UTC

        seconds = (self.expiry.astimezone(UTC) - as_of.astimezone(UTC)).total_seconds()
        return max(0.0, seconds / (days_per_year * 86400))


class OptionObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    contract: OptionContract
    spot: Decimal = Field(gt=0)
    bid: Decimal = Field(ge=0)
    ask: Decimal = Field(ge=0)
    last: Decimal | None = Field(default=None, ge=0)
    volume: int | None = Field(default=None, ge=0, strict=True)
    open_interest: int | None = Field(default=None, ge=0, strict=True)
    implied_volatility: float | None = Field(default=None, ge=0)
    exchange_timestamp: AwareDatetime
    receive_timestamp: AwareDatetime
    provenance: Provenance

    @field_validator("exchange_timestamp", "receive_timestamp", mode="before")
    @classmethod
    def explicit_time(cls, value):
        return _require_action_microseconds(value)

    @field_validator("exchange_timestamp", "receive_timestamp")
    @classmethod
    def absolute_timestamp(cls, value):
        return value.astimezone(UTC)

    @field_validator("implied_volatility", mode="before")
    @classmethod
    def no_boolean_iv(cls, value):
        if isinstance(value, bool):
            raise ValueError("volatility cannot be boolean")
        return value

    @model_validator(mode="after")
    def consistent(self):
        if self.receive_timestamp < self.exchange_timestamp:
            raise ValueError("receive timestamp precedes exchange timestamp")
        if self.exchange_timestamp >= self.contract.expiry:
            raise ValueError("Expired observations are not tradable option quotes")
        if self.bid > self.ask:
            raise ValueError("crossed option quote")
        for price in (self.bid, self.ask, self.last):
            if price is not None and price % self.contract.tick_size != 0:
                raise ValueError("premium violates contract tick")
        return self

    @property
    def mid(self) -> Decimal:
        return (self.bid + self.ask) / 2

    @property
    def synthetic(self) -> bool:
        return self.provenance.synthetic

    @property
    def iv_status(self) -> str:
        return "MISSING" if self.implied_volatility is None else "SUPPLIED_UNVERIFIED"

    def require_available(self, as_of: datetime, *, max_age_seconds: float) -> None:
        import math

        if not isinstance(as_of, datetime) or as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("as_of must be aware")
        if (
            isinstance(max_age_seconds, bool)
            or not math.isfinite(max_age_seconds)
            or max_age_seconds < 0
        ):
            raise ValueError("max_age_seconds must be nonnegative finite")
        as_of = as_of.astimezone(UTC)
        if self.receive_timestamp > as_of or self.exchange_timestamp > as_of:
            raise ValueError("future observation not yet available")
        if as_of >= self.contract.expiry:
            raise ValueError("contract expired at as_of")
        if (as_of - self.exchange_timestamp).total_seconds() > max_age_seconds:
            raise ValueError("stale option observation")
