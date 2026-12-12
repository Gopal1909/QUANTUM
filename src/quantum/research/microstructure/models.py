"""Market microstructure data models for Level 1, Level 2 and event-driven updates."""

from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from quantum.data.models import InstrumentId


class Side(StrEnum):
    BID = "BID"
    ASK = "ASK"


class BookAction(StrEnum):
    SNAPSHOT = "SNAPSHOT"
    ADD = "ADD"
    MODIFY = "MODIFY"
    DELETE = "DELETE"
    CLEAR = "CLEAR"
    TRADE = "TRADE"


class AggressorSide(StrEnum):
    BUY = "BUY"
    SELL = "SELL"
    UNKNOWN = "UNKNOWN"


class PriceLevel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    price: float = Field(gt=0.0)
    size: float = Field(ge=0.0)
    order_count: int | None = Field(default=None, ge=0)


class Level1Quote(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    instrument: InstrumentId
    exchange_timestamp: AwareDatetime
    receive_timestamp: AwareDatetime
    bid_price: float = Field(gt=0.0)
    bid_size: float = Field(ge=0.0)
    ask_price: float = Field(gt=0.0)
    ask_size: float = Field(ge=0.0)
    sequence_number: int | None = None
    source: str = "synthetic"

    @property
    def mid_price(self) -> float:
        return (self.bid_price + self.ask_price) / 2.0

    @property
    def spread(self) -> float:
        return self.ask_price - self.bid_price

    @property
    def spread_bps(self) -> float:
        mid = self.mid_price
        return (self.spread / mid) * 10000.0 if mid > 0 else 0.0


class Level2Snapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    instrument: InstrumentId
    exchange_timestamp: AwareDatetime
    receive_timestamp: AwareDatetime
    bids: list[PriceLevel]
    asks: list[PriceLevel]
    sequence_number: int | None = None
    source: str = "synthetic"


class BookUpdate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    instrument: InstrumentId
    exchange_timestamp: AwareDatetime
    receive_timestamp: AwareDatetime
    sequence_number: int
    action: BookAction
    side: Side
    price: float = Field(gt=0.0)
    size: float = Field(ge=0.0)
    source: str = "synthetic"


class TradeEvent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    instrument: InstrumentId
    exchange_timestamp: AwareDatetime
    receive_timestamp: AwareDatetime
    price: float = Field(gt=0.0)
    size: float = Field(gt=0.0)
    sequence_number: int | None = None
    aggressor_side: AggressorSide = AggressorSide.UNKNOWN
    source: str = "synthetic"
