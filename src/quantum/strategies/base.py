"""Immutable observations and read-only strategy context. No broker authority."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from quantum.data.models import InstrumentId


class MarketBar(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    instrument: InstrumentId
    timestamp: AwareDatetime
    available_at: AwareDatetime
    open: float = Field(gt=0, strict=True)
    high: float = Field(gt=0, strict=True)
    low: float = Field(gt=0, strict=True)
    close: float = Field(gt=0, strict=True)
    volume: int = Field(ge=0, strict=True)

    @model_validator(mode="after")
    def coherent(self):
        if self.available_at < self.timestamp:
            raise ValueError("Bar cannot be known before interval end")
        if self.high < max(self.open, self.close, self.low) or self.low > min(
            self.open, self.close
        ):
            raise ValueError("Invalid OHLC bounds")
        return self


class Signal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    instrument: InstrumentId
    timestamp: AwareDatetime
    target_weight: float = Field(ge=0, le=1, strict=True)
    reason: str = ""


@dataclass(frozen=True)
class StrategyContext:
    as_of: datetime
    cash: float
    equity: float
    positions: Mapping[str, int]

    def __post_init__(self):
        if self.as_of.tzinfo is None or self.as_of.utcoffset() is None:
            raise ValueError("Context requires timezone-aware decision time")
        if not math.isfinite(self.cash) or not math.isfinite(self.equity) or self.equity <= 0:
            raise ValueError("Context requires finite cash and positive equity")
        positions = dict(self.positions)
        if any(type(value) is not int or value < 0 for value in positions.values()):
            raise ValueError("Initial SDK supports only nonnegative integral holdings")
        object.__setattr__(self, "positions", MappingProxyType(positions))


class Strategy:
    """Long-only incremental research SDK. Engine, not strategy, owns execution.

    Implementations consume one completed bar at a time. Open-order reservation
    and global portfolio constraints belong to the execution/risk controller.
    This is not a security boundary against malicious in-process Python.
    """

    def __init__(self, name: str):
        if not name.strip():
            raise ValueError("Strategy name cannot be empty")
        self.name = name
        self._active = False
        self._blocked = False
        self._latest: dict[str, MarketBar] = {}
        self._decisions: set[tuple[str, datetime]] = set()
        self._sequence = 0
        self.events: list[dict] = []

    def initialize(self, context: StrategyContext) -> None:
        if self._active:
            raise RuntimeError("Strategy already initialized")
        self._active = True
        self._blocked = False
        self._latest.clear()
        self._decisions.clear()
        self._sequence = 0
        self.events.clear()

    def on_market_data(self, bar: MarketBar) -> None:
        if not self._active:
            raise RuntimeError("Strategy must be initialized")
        previous = self._latest.get(bar.instrument)
        if previous and (
            bar.timestamp <= previous.timestamp or bar.available_at < previous.available_at
        ):
            raise ValueError("Out-of-order or duplicate strategy observation")
        self._latest[bar.instrument] = bar

    def generate_signals(self, context: StrategyContext) -> list[Signal]:
        raise NotImplementedError("Use an explicit strategy implementation")

    def calculate_position_size(self, signal: Signal, context: StrategyContext) -> int:
        bar = self._latest[signal.instrument]
        if signal.timestamp != context.as_of or bar.available_at > context.as_of:
            raise ValueError("Signal or bar not available at decision time")
        if bar.available_at != context.as_of:
            raise ValueError("Cannot size stale bars as current observations")
        return math.floor(signal.target_weight * context.equity / bar.close)

    def generate_orders(self, signals: list[Signal], context: StrategyContext):
        from quantum.execution.models import Order, Side

        if not self._active or self._blocked:
            return []
        decisions = set()
        sequence = self._sequence
        orders = []
        for signal in signals:
            key = (signal.instrument, signal.timestamp)
            if key in self._decisions or key in decisions:
                continue
            target = self.calculate_position_size(signal, context)
            delta = target - context.positions.get(signal.instrument, 0)
            decisions.add(key)
            if delta:
                sequence += 1
                orders.append(
                    Order(
                        order_id=f"{self.name}-{sequence:08d}",
                        strategy=self.name,
                        instrument=signal.instrument,
                        side=Side.BUY if delta > 0 else Side.SELL,
                        quantity=abs(delta),
                        submitted_at=context.as_of,
                    )
                )
        # A rejected batch must not consume decisions or order IDs.
        self._decisions.update(decisions)
        self._sequence = sequence
        return orders

    def on_fill(self, event: dict) -> None:
        self.events.append({"kind": "fill", **event})

    def on_order_update(self, event: dict) -> None:
        self.events.append({"kind": "order", **event})

    def on_risk_event(self, event: dict) -> None:
        self._blocked = True
        self.events.append({"kind": "risk", **event})

    def shutdown(self) -> None:
        self._active = False
