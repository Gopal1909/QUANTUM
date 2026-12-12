"""Synthetic Limit Order Book (LOB) event generator for testing and calibration.

Strictly marked with source="synthetic" and synthetic=True.
Never represents real exchange matching engine or queue priority data.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from .models import (
    AggressorSide,
    BookAction,
    BookUpdate,
    Level2Snapshot,
    PriceLevel,
    Side,
    TradeEvent,
)

KOLKATA = ZoneInfo("Asia/Kolkata")


def generate_synthetic_lob_stream(
    instrument: str = "NSE:SYNTH_EQ",
    n_events: int = 200,
    seed: int = 42,
    initial_mid: float = 1000.0,
    tick_size: float = 0.05,
    levels: int = 5,
) -> list[Level2Snapshot | BookUpdate | TradeEvent]:
    """Generate a realistic, deterministic sequence of order-book events."""
    rng = np.random.default_rng(seed)
    base_time = datetime(2024, 1, 1, 9, 15, 0, tzinfo=KOLKATA)

    # Initial state
    half_spread = tick_size * 2
    bids = [
        PriceLevel(
            price=round(initial_mid - half_spread - i * tick_size, 2),
            size=float(rng.integers(50, 500)),
        )
        for i in range(levels)
    ]
    asks = [
        PriceLevel(
            price=round(initial_mid + half_spread + i * tick_size, 2),
            size=float(rng.integers(50, 500)),
        )
        for i in range(levels)
    ]

    events: list[Level2Snapshot | BookUpdate | TradeEvent] = [
        Level2Snapshot(
            instrument=instrument,
            exchange_timestamp=base_time,
            receive_timestamp=base_time,
            bids=bids,
            asks=asks,
            sequence_number=1,
            source="synthetic",
        )
    ]

    curr_time = base_time
    curr_seq = 1

    # Book state cache for generation
    active_bids = {b.price: b.size for b in bids}
    active_asks = {a.price: a.size for a in asks}

    for _ in range(n_events - 1):
        curr_seq += 1
        delta_ms = int(rng.integers(10, 300))
        curr_time = curr_time + timedelta(milliseconds=delta_ms)

        best_b = max(active_bids.keys()) if active_bids else initial_mid - tick_size
        best_a = min(active_asks.keys()) if active_asks else initial_mid + tick_size

        is_trade = bool(rng.random() < 0.25)

        if is_trade and active_bids and active_asks:
            side = AggressorSide.BUY if rng.random() < 0.5 else AggressorSide.SELL
            if side == AggressorSide.BUY:
                price = best_a
                size = float(min(rng.integers(10, 100), active_asks[best_a]))
                # Trade consumes ask liquidity
                new_size = active_asks[best_a] - size
                if new_size <= 0:
                    del active_asks[best_a]
                else:
                    active_asks[best_a] = new_size
            else:
                price = best_b
                size = float(min(rng.integers(10, 100), active_bids[best_b]))
                # Trade consumes bid liquidity
                new_size = active_bids[best_b] - size
                if new_size <= 0:
                    del active_bids[best_b]
                else:
                    active_bids[best_b] = new_size

            events.append(
                TradeEvent(
                    instrument=instrument,
                    exchange_timestamp=curr_time,
                    receive_timestamp=curr_time,
                    sequence_number=curr_seq,
                    price=price,
                    size=size,
                    aggressor_side=side,
                    source="synthetic",
                )
            )
        else:
            # Book update
            b_side = Side.BID if rng.random() < 0.5 else Side.ASK
            action = BookAction.MODIFY if rng.random() < 0.8 else BookAction.ADD
            size = float(rng.integers(20, 300))

            if b_side == Side.BID:
                # Place strictly below current best ask
                max_allowed_bid = best_a - tick_size
                offset = int(rng.integers(0, levels + 1))
                price = round(max_allowed_bid - offset * tick_size, 2)
                if price <= 0:
                    price = round(tick_size, 2)
                if not active_asks or price < min(active_asks.keys()):
                    active_bids[price] = size
                else:
                    continue
            else:
                # Place strictly above current best bid
                min_allowed_ask = best_b + tick_size
                offset = int(rng.integers(0, levels + 1))
                price = round(min_allowed_ask + offset * tick_size, 2)
                if not active_bids or price > max(active_bids.keys()):
                    active_asks[price] = size
                else:
                    continue

            events.append(
                BookUpdate(
                    instrument=instrument,
                    exchange_timestamp=curr_time,
                    receive_timestamp=curr_time,
                    sequence_number=curr_seq,
                    action=action,
                    side=b_side,
                    price=price,
                    size=size,
                    source="synthetic",
                )
            )

    return events
