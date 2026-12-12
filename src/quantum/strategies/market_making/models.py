"""Immutable contracts. No live mode, shorting, broker or transport exists."""

from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from quantum.data.models import InstrumentId
from quantum.execution.models import Side


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class MMConfig(Record):
    mode: Literal["SYNTHETIC_SIMULATION"] = "SYNTHETIC_SIMULATION"
    instrument: InstrumentId = "NSE:SYNTH_MM"
    initial_cash: Decimal = Field(default=Decimal("100000"), gt=0)
    initial_inventory: int = Field(default=20, ge=0, strict=True)
    target_inventory: int = Field(default=20, ge=0, strict=True)
    inventory_limit: int = Field(default=100, gt=0, strict=True)
    quote_size: int = Field(default=10, gt=0, strict=True)
    tick: Decimal = Field(default=Decimal("0.05"), gt=0)
    half_spread: Decimal = Field(default=Decimal("0.05"), gt=0)
    min_spread: Decimal = Field(default=Decimal("0.05"), gt=0)
    policy: Literal["fixed", "inventory", "microprice", "ofi", "avellaneda"] = "fixed"
    gamma: float = Field(default=0.1, ge=0)
    k: float = Field(default=20.0, gt=0)
    sigma: float = Field(default=0.1, ge=0)
    horizon_seconds: float = Field(default=5.0, ge=0)
    feature_coefficient: float = Field(default=0.0001, ge=0)
    queue_scenario: Literal["optimistic", "baseline", "conservative"] = "baseline"
    cancellation_ahead_fraction: float = Field(default=0.0, ge=0, le=1)
    trade_through_fraction: float = Field(default=0.25, ge=0, le=1)
    fill_mode: Literal["queue", "conditional"] = "queue"
    arrival_rate: float = Field(default=2.0, ge=0)
    maker_bps: Decimal = Field(default=Decimal("1"), ge=0)
    taker_bps: Decimal = Field(default=Decimal("3"), ge=0)
    operational_cost_per_fill: Decimal = Field(default=Decimal("0"), ge=0)
    hedge_slippage_bps: Decimal = Field(default=Decimal("2"), ge=0)
    hedge_threshold: int = Field(default=40, gt=0, strict=True)
    hedge_fraction: float = Field(default=0.5, gt=0, le=1)
    hedge_instrument: InstrumentId = "NSE:SYNTH_MM"
    hedging: bool = True
    signal_ms: float = Field(default=0.0, ge=0)
    decision_ms: float = Field(default=0.0, ge=0)
    submission_ms: float = Field(default=10.0, ge=0)
    processing_ms: float = Field(default=1.0, ge=0)
    acknowledgement_ms: float = Field(default=5.0, ge=0)
    cancellation_ms: float = Field(default=10.0, ge=0)
    feed_ms: float = Field(default=0.0, ge=0)
    hedge_ms: float = Field(default=20.0, ge=0)
    jitter_ms: float = Field(default=0.0, ge=0)
    refresh_ms: float = Field(default=300.0, gt=0)
    quote_ttl_ms: float = Field(default=2000.0, gt=0)
    max_data_age_ms: float = Field(default=1000.0, gt=0)
    markout_max_lag_ms: float = Field(default=250.0, ge=0)
    seed: int = Field(default=42, ge=0, strict=True)

    @model_validator(mode="after")
    def limits(self):
        if max(self.initial_inventory, self.target_inventory) > self.inventory_limit:
            raise ValueError("initial and target inventory must fit limit")
        if self.hedge_instrument != self.instrument:
            raise ValueError("Only same-instrument inventory reduction is implemented")
        return self


class Scenario(Record):
    name: Literal[
        "balanced",
        "buyers",
        "sellers",
        "high_volatility",
        "low_liquidity",
        "withdrawal",
        "jump",
        "regime_change",
        "adverse_selection",
        "stale",
        "one_sided",
        "reopening",
    ] = "balanced"
    synthetic: Literal[True] = True
    seed: int = Field(default=42, ge=0, strict=True)
    steps: int = Field(default=120, ge=4, strict=True)
    initial_mid: Decimal = Field(default=Decimal("100"), gt=1)
    tick: Decimal = Field(default=Decimal("0.05"), gt=0)
    interval_ms: int = Field(default=100, gt=0, strict=True)
    depth: int = Field(default=20, gt=0, strict=True)
    trade_size: int = Field(default=30, gt=0, strict=True)


class Quote(Record):
    order_id: str = Field(min_length=1)
    side: Side
    price: Decimal = Field(gt=0)
    quantity: int = Field(gt=0, strict=True)
    created_at: AwareDatetime
    synthetic: Literal[True] = True


class MakerFill(Record):
    fill_id: str = Field(min_length=1)
    order_id: str = Field(min_length=1)
    side: Side
    price: Decimal = Field(gt=0)
    quantity: int = Field(gt=0, strict=True)
    timestamp: AwareDatetime
    reference_mid: Decimal = Field(gt=0)
    fair_before: Decimal = Field(gt=0)
    inventory_before: int = Field(ge=0, strict=True)
    inventory_after: int = Field(ge=0, strict=True)
    quote_age_seconds: float = Field(ge=0)
    regime: str = "synthetic"
    kind: Literal["MAKER", "HEDGE", "INITIAL"] = "MAKER"
    synthetic: Literal[True] = True
