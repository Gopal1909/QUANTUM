"""Seeded toy regimes, not a model of NSE matching or price formation."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from typing import Literal, get_args
from zoneinfo import ZoneInfo

import numpy as np

from quantum.research.microstructure.models import (
    AggressorSide,
    Level2Snapshot,
    PriceLevel,
    TradeEvent,
)

from .models import Scenario

SCENARIOS = get_args(Scenario.model_fields["name"].annotation)


@dataclass(frozen=True)
class SyntheticTape:
    events: tuple[Level2Snapshot | TradeEvent, ...]
    name: str
    seed: int
    synthetic: Literal[True] = True

    @property
    def dataset_version(self) -> str:
        payload = "\n".join(e.model_dump_json() for e in self.events)
        return "v1_" + sha256(payload.encode()).hexdigest()


def generate_scenario(scenario: Scenario) -> SyntheticTape:
    scenario = Scenario.model_validate(scenario.model_dump())
    rng = np.random.default_rng(scenario.seed)
    base = datetime(2024, 1, 2, 9, 15, tzinfo=ZoneInfo("Asia/Kolkata"))
    mid = scenario.initial_mid
    events = []
    seq = 0
    for i in range(scenario.steps):
        name = scenario.name
        volatility = (
            3
            if name == "high_volatility" or (name == "regime_change" and i >= scenario.steps // 2)
            else 1
        )
        movement = int(rng.choice([-1, 0, 1], p=[0.25, 0.5, 0.25])) * volatility
        if name == "adverse_selection" and i > 0:
            # Toy informed flow: previous aggressor predicts the NEXT innovation.
            # This privileged generator information is never given to the strategy.
            previous_trade = events[-1]
            movement = 3 if previous_trade.aggressor_side == AggressorSide.BUY else -3
        if name in {"jump", "reopening"} and i == scenario.steps // 2:
            movement += 20 if name == "jump" else -20
        mid = max(Decimal("2"), mid + movement * scenario.tick)
        half = scenario.tick * (4 if name in {"low_liquidity", "reopening"} else 1)
        depth = scenario.depth
        if name == "low_liquidity" or (name == "withdrawal" and i > scenario.steps // 2):
            depth = max(1, depth // 10)
        bid_depth = depth * (4 if name == "one_sided" else 1)
        ask_depth = depth
        t = base + timedelta(milliseconds=i * scenario.interval_ms)
        delay = 3000 if name == "stale" and i >= scenario.steps // 2 else 1
        receive = t + timedelta(milliseconds=delay)
        seq += 1
        events.append(
            Level2Snapshot(
                instrument="NSE:SYNTH_MM",
                exchange_timestamp=t,
                receive_timestamp=receive,
                sequence_number=seq,
                source="synthetic",
                bids=[
                    PriceLevel(
                        price=float(mid - half - j * scenario.tick), size=bid_depth * (j + 1)
                    )
                    for j in range(3)
                ],
                asks=[
                    PriceLevel(
                        price=float(mid + half + j * scenario.tick), size=ask_depth * (j + 1)
                    )
                    for j in range(3)
                ],
            )
        )
        buy_prob = 0.9 if name in {"buyers", "one_sided"} else 0.1 if name == "sellers" else 0.5
        buy = rng.random() < buy_prob
        # Aggressor is sampled now; only the generator conditions a later move on it.
        seq += 1
        trade_at = t + timedelta(milliseconds=scenario.interval_ms * 0.5)
        events.append(
            TradeEvent(
                instrument="NSE:SYNTH_MM",
                exchange_timestamp=trade_at,
                receive_timestamp=trade_at + timedelta(milliseconds=delay),
                sequence_number=seq,
                source="synthetic",
                price=float(mid + half if buy else mid - half),
                size=float(scenario.trade_size),
                aggressor_side=AggressorSide.BUY if buy else AggressorSide.SELL,
            )
        )
    return SyntheticTape(tuple(events), scenario.name, scenario.seed)
