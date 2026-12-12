"""Explicitly fictional, versioned transaction charges for offline simulation."""

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, DecimalException
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from quantum.execution.models import Side

BasisPoints = Annotated[Decimal, Field(ge=0, le=10000)]


class CostSchedule(BaseModel):
    """No built-in legal rates; all charge inputs default to zero."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    version: str = Field(min_length=1, strict=True)
    effective_from: date
    effective_to: date
    source: str = Field(min_length=1, strict=True)
    synthetic: bool = Field(strict=True)
    brokerage_bps: BasisPoints = Decimal("0")
    stt_buy_bps: BasisPoints = Decimal("0")
    stt_sell_bps: BasisPoints = Decimal("0")
    exchange_bps: BasisPoints = Decimal("0")
    sebi_bps: BasisPoints = Decimal("0")
    stamp_buy_bps: BasisPoints = Decimal("0")
    other_bps: BasisPoints = Decimal("0")
    gst_rate: Decimal = Field(default=Decimal("0"), ge=0, le=1)

    @field_validator("version", "source")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("version and source must not be blank")
        return value

    @field_validator(
        "brokerage_bps",
        "stt_buy_bps",
        "stt_sell_bps",
        "exchange_bps",
        "sebi_bps",
        "stamp_buy_bps",
        "other_bps",
        "gst_rate",
        mode="before",
    )
    @classmethod
    def not_boolean(cls, value):
        if isinstance(value, bool):
            raise ValueError("charge rates must not be boolean")
        return value

    @model_validator(mode="after")
    def valid_scope(self):
        if self.effective_to < self.effective_from:
            raise ValueError("effective_to must be on or after effective_from")
        if not self.synthetic:
            raise ValueError("only synthetic cost schedules are supported")
        return self

    def charges(
        self,
        quantity: int,
        price: Decimal | float | str,
        side: Side | str,
        when: datetime,
    ) -> dict[str, Decimal]:
        """Round each component half-up; GST uses rounded brokerage + exchange + sebi.

        This deliberately simplified GST base is a simulation convention, not law.
        Effective dates are inclusive Asia/Kolkata calendar dates.
        """
        if type(quantity) is not int or quantity <= 0:
            raise ValueError("quantity must be a positive integer")
        if isinstance(price, bool) or not isinstance(price, (Decimal, int, float, str)):
            raise ValueError("price must be a finite positive number")
        try:
            amount = Decimal(str(price))
        except DecimalException as exc:
            raise ValueError("price must be a finite positive number") from exc
        if not amount.is_finite() or amount <= 0:
            raise ValueError("price must be a finite positive number")
        try:
            direction = Side(side)
        except (ValueError, TypeError) as exc:
            raise ValueError("side must be BUY or SELL") from exc
        if not isinstance(when, datetime) or when.tzinfo is None or when.utcoffset() is None:
            raise ValueError("when must be a timezone-aware datetime")
        local_date = when.astimezone(ZoneInfo("Asia/Kolkata")).date()
        if not self.effective_from <= local_date <= self.effective_to:
            raise ValueError("fill date outside cost schedule effective interval")
        rates = {
            "brokerage": self.brokerage_bps,
            "stt": self.stt_buy_bps if direction == Side.BUY else self.stt_sell_bps,
            "exchange": self.exchange_bps,
            "sebi": self.sebi_bps,
            "stamp": self.stamp_buy_bps if direction == Side.BUY else Decimal("0"),
            "other": self.other_bps,
        }
        try:
            turnover = amount * quantity
            result = {
                name: (turnover * rate / Decimal("10000")).quantize(
                    Decimal("0.01"),
                    rounding=ROUND_HALF_UP,
                )
                for name, rate in rates.items()
            }
            result["gst"] = (
                (result["brokerage"] + result["exchange"] + result["sebi"]) * self.gst_rate
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            result["total"] = sum(result.values(), Decimal("0.00"))
        except DecimalException as exc:
            raise ValueError("charges exceed Decimal arithmetic capacity") from exc
        return result

    @classmethod
    def synthetic_example(cls) -> "CostSchedule":
        """Arbitrary fictional rates, not an Indian tax or brokerage schedule."""
        return cls(
            version="synthetic-example-v1",
            effective_from=date(2000, 1, 1),
            effective_to=date(2099, 12, 31),
            source="SYNTHETIC_NOT_INDIAN_LEGAL_RATES",
            synthetic=True,
            brokerage_bps=Decimal("7"),
            stt_buy_bps=Decimal("2"),
            stt_sell_bps=Decimal("9"),
            exchange_bps=Decimal("3"),
            sebi_bps=Decimal("1"),
            stamp_buy_bps=Decimal("4"),
            other_bps=Decimal("0.5"),
            gst_rate=Decimal("0.07"),
        )
