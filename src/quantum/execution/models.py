"""Immutable, validated simulation order/fill records."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from quantum.data.models import InstrumentId


class Side(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(StrEnum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"


class OrderStatus(StrEnum):
    ACKNOWLEDGED = "ACKNOWLEDGED"
    REJECTED = "REJECTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"


class Order(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    order_id: str = Field(min_length=1)
    strategy: str = Field(min_length=1)
    instrument: InstrumentId
    side: Side
    quantity: int = Field(gt=0, strict=True)
    submitted_at: datetime
    order_type: OrderType = OrderType.MARKET
    limit_price: float | None = Field(default=None, gt=0, strict=True)
    stop_price: float | None = Field(default=None, gt=0, strict=True)

    @field_validator("submitted_at", mode="before")
    @classmethod
    def no_numeric_epoch(cls, value):
        if not isinstance(value, (datetime, str)):
            raise ValueError("Submission time requires an explicit aware datetime or ISO string")
        return value

    @field_validator("submitted_at")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Order submission time must be timezone-aware")
        return value

    @model_validator(mode="after")
    def validate_prices(self):
        if self.order_type == OrderType.LIMIT:
            if self.limit_price is None or self.stop_price is not None:
                raise ValueError("LIMIT requires only limit_price")
        elif self.order_type == OrderType.STOP:
            if self.stop_price is None or self.limit_price is not None:
                raise ValueError("STOP requires only stop_price")
        elif self.limit_price is not None or self.stop_price is not None:
            raise ValueError("MARKET has no limit or stop price")
        return self
