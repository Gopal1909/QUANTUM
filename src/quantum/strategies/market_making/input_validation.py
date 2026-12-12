"""Shared non-economic input certification before direct replay or fold slicing."""

from decimal import Decimal

from quantum.research.microstructure.models import (
    BookAction,
    BookUpdate,
    Level2Snapshot,
    TradeEvent,
)

from .models import MMConfig
from .scenarios import SyntheticTape


def validate_tape(tape: SyntheticTape, config: MMConfig) -> tuple:
    config = MMConfig.model_validate(config.model_dump())
    if not isinstance(tape, SyntheticTape) or tape.synthetic is not True or not tape.events:
        raise ValueError("Explicit nonempty synthetic tape required")
    previous, sequence = None, None
    validated = []
    for raw in tape.events:
        if not isinstance(raw, (Level2Snapshot, TradeEvent, BookUpdate)):
            raise ValueError("Unsupported market event")
        event = type(raw).model_validate(raw.model_dump())
        if isinstance(event, Level2Snapshot):
            bids = sorted(level.price for level in event.bids)
            asks = sorted(level.price for level in event.asks)
            if (
                not bids
                or not asks
                or max(bids) >= min(asks)
                or len(bids) != len(set(bids))
                or len(asks) != len(set(asks))
                or any(level.size <= 0 for level in (*event.bids, *event.asks))
            ):
                raise ValueError("Invalid snapshot: incomplete, duplicate, locked or crossed depth")
            prices = [level.price for level in (*event.bids, *event.asks)]
        else:
            if isinstance(event, BookUpdate) and event.action not in {
                BookAction.ADD,
                BookAction.MODIFY,
                BookAction.DELETE,
                BookAction.CLEAR,
            }:
                raise ValueError("Unsupported depth update action")
            prices = [event.price]
        for price in prices:
            ticks = Decimal(str(price)) / config.tick
            if abs(ticks - ticks.to_integral_value()) > Decimal("1e-9"):
                raise ValueError("Market price violates instrument tick")
        if event.source != "synthetic" or event.instrument != config.instrument:
            raise ValueError("Instrument/source mismatch in original tape")
        if event.receive_timestamp < event.exchange_timestamp:
            raise ValueError("Invalid receive/exchange time")
        if previous is not None and event.exchange_timestamp < previous:
            raise ValueError("Out-of-order exchange tape")
        if (
            type(event.sequence_number) is not int
            or event.sequence_number < 0
            or (sequence is not None and event.sequence_number != sequence + 1)
        ):
            raise ValueError("Duplicate or sequence gap in original tape")
        previous, sequence = event.exchange_timestamp, event.sequence_number
        validated.append(event)
    if not isinstance(validated[0], Level2Snapshot):
        raise ValueError("Initial snapshot required")
    return tuple(validated)
