"""Deterministic event-driven Limit Order Book (LOB) reconstruction engine."""

from datetime import datetime

from .models import (
    AggressorSide,
    BookAction,
    BookUpdate,
    Level2Snapshot,
    PriceLevel,
    Side,
    TradeEvent,
)


class LimitOrderBook:
    """Deterministic order book reconstruction engine maintaining price-level depth."""

    def __init__(self, instrument: str):
        self.instrument = instrument
        self._bids: dict[float, float] = {}  # price -> total quantity
        self._asks: dict[float, float] = {}  # price -> total quantity

        self.is_valid: bool = False
        self.is_crossed: bool = False
        self.is_locked: bool = False
        self.last_sequence_number: int | None = None
        self.sequence_gap_detected: bool = False
        self.duplicate_event_count: int = 0
        self.last_update_time: datetime | None = None
        self.last_trade_price: float | None = None
        self.cumulative_trade_volume: float = 0.0

    @property
    def best_bid(self) -> PriceLevel | None:
        if not self._bids:
            return None
        p = max(self._bids.keys())
        return PriceLevel(price=p, size=self._bids[p])

    @property
    def best_ask(self) -> PriceLevel | None:
        if not self._asks:
            return None
        p = min(self._asks.keys())
        return PriceLevel(price=p, size=self._asks[p])

    def mid_price(self) -> float | None:
        bb = self.best_bid
        ba = self.best_ask
        if bb is not None and ba is not None:
            return (bb.price + ba.price) / 2.0
        return None

    def spread(self) -> float | None:
        bb = self.best_bid
        ba = self.best_ask
        if bb is not None and ba is not None:
            return ba.price - bb.price
        return None

    def get_depth(self, levels: int = 5) -> tuple[list[PriceLevel], list[PriceLevel]]:
        sorted_bids = [
            PriceLevel(price=p, size=self._bids[p])
            for p in sorted(self._bids.keys(), reverse=True)[:levels]
        ]
        sorted_asks = [
            PriceLevel(price=p, size=self._asks[p]) for p in sorted(self._asks.keys())[:levels]
        ]
        return sorted_bids, sorted_asks

    def _check_crossed_locked(self) -> None:
        bb = self.best_bid
        ba = self.best_ask
        if bb is not None and ba is not None:
            self.is_crossed = bb.price > ba.price
            self.is_locked = bb.price == ba.price
        else:
            self.is_crossed = False
            self.is_locked = False

    def apply_snapshot(self, snapshot: Level2Snapshot) -> None:
        """Synchronize or resynchronize the order book from a Level 2 snapshot."""
        if snapshot.instrument != self.instrument:
            raise ValueError(f"Snapshot instrument {snapshot.instrument} != {self.instrument}")

        self._bids.clear()
        self._asks.clear()

        for level in snapshot.bids:
            if level.size > 0:
                self._bids[level.price] = level.size

        for level in snapshot.asks:
            if level.size > 0:
                self._asks[level.price] = level.size

        self.is_valid = True
        self.sequence_gap_detected = False
        self.last_sequence_number = snapshot.sequence_number
        self.last_update_time = snapshot.exchange_timestamp
        self._check_crossed_locked()

    def apply_update(self, update: BookUpdate) -> bool:
        """Process an incremental order book update deterministically."""
        if update.instrument != self.instrument:
            raise ValueError(f"Update instrument {update.instrument} != {self.instrument}")

        # Check sequence continuity
        if self.last_sequence_number is not None:
            if update.sequence_number <= self.last_sequence_number:
                self.duplicate_event_count += 1
                return False  # Duplicate or stale event ignored
            if update.sequence_number > self.last_sequence_number + 1:
                # Sequence gap detected! Mark book invalid until resync snapshot
                self.sequence_gap_detected = True
                self.is_valid = False
                return False

        if not self.is_valid:
            # Cannot apply incremental update to an unsynchronized or gap-invalidated book
            return False

        # Apply update
        book_side = self._bids if update.side == Side.BID else self._asks

        if update.action == BookAction.ADD:
            book_side[update.price] = book_side.get(update.price, 0.0) + update.size
        elif update.action == BookAction.MODIFY:
            if update.size <= 0.0:
                book_side.pop(update.price, None)
            else:
                book_side[update.price] = update.size
        elif update.action == BookAction.DELETE:
            book_side.pop(update.price, None)
        elif update.action == BookAction.CLEAR:
            book_side.clear()

        self.last_sequence_number = update.sequence_number
        self.last_update_time = update.exchange_timestamp
        self._check_crossed_locked()
        return True

    def apply_trade(self, trade: TradeEvent, consume_liquidity: bool = True) -> bool:
        """Process a trade event, update channel sequence, and optionally consume liquidity."""
        if trade.instrument != self.instrument:
            raise ValueError(f"Trade instrument {trade.instrument} != {self.instrument}")

        if trade.sequence_number is not None and self.last_sequence_number is not None:
            if trade.sequence_number <= self.last_sequence_number:
                self.duplicate_event_count += 1
                return False
            if trade.sequence_number > self.last_sequence_number + 1:
                self.sequence_gap_detected = True
                self.is_valid = False
                return False
            self.last_sequence_number = trade.sequence_number

        self.last_trade_price = trade.price
        self.cumulative_trade_volume += trade.size
        self.last_update_time = trade.exchange_timestamp

        if consume_liquidity:
            if trade.aggressor_side == AggressorSide.BUY and trade.price in self._asks:
                new_size = self._asks[trade.price] - trade.size
                if new_size <= 0:
                    del self._asks[trade.price]
                else:
                    self._asks[trade.price] = new_size
            elif trade.aggressor_side == AggressorSide.SELL and trade.price in self._bids:
                new_size = self._bids[trade.price] - trade.size
                if new_size <= 0:
                    del self._bids[trade.price]
                else:
                    self._bids[trade.price] = new_size
            self._check_crossed_locked()

        return True
