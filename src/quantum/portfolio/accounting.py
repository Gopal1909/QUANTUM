"""In-memory Decimal accounting for fully funded, long-only simulation."""

from dataclasses import dataclass
from decimal import Decimal, DecimalException

from quantum.execution.models import Side

Number = Decimal | int | float | str


def _number(value: Number, name: str, *, positive: bool = False) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, float, str)):
        raise ValueError(f"{name} must be a finite number")
    try:
        result = Decimal(str(value))
    except DecimalException as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not result.is_finite() or result < 0 or (positive and result == 0):
        requirement = "positive" if positive else "nonnegative"
        raise ValueError(f"{name} must be finite and {requirement}")
    return result


@dataclass(frozen=True)
class Position:
    """Open quantity and weighted average acquisition price, excluding fees."""

    quantity: int
    average_cost: Decimal


class Account:
    """An account changes only when an explicit execution fill is applied."""

    def __init__(self, initial_cash: Number):
        self._initial_cash = _number(initial_cash, "initial_cash")
        self._cash = self._initial_cash
        self._realized_pnl = Decimal("0")
        self._total_fees = Decimal("0")
        self._positions: dict[str, Position] = {}
        self._fills: dict[str, tuple[str, Side, int, Decimal, Decimal]] = {}

    @property
    def initial_cash(self) -> Decimal:
        return self._initial_cash

    @property
    def cash(self) -> Decimal:
        return self._cash

    @property
    def realized_pnl(self) -> Decimal:
        return self._realized_pnl

    @property
    def total_fees(self) -> Decimal:
        return self._total_fees

    @property
    def positions(self) -> dict[str, Position]:
        return dict(self._positions)

    def quantities(self) -> dict[str, int]:
        return {instrument: position.quantity for instrument, position in self._positions.items()}

    def apply_fill(
        self,
        fill_id: str,
        instrument: str,
        side: Side | str,
        quantity: int,
        price: Number,
        fees: Number = 0,
    ) -> bool:
        """Apply a unique fill atomically, or return False for an exact replay.

        Identity comparison uses validated Decimal values, so 10 and '10.0'
        represent the same price. Each partial execution needs its own fill ID.
        """
        if not isinstance(fill_id, str) or not fill_id.strip():
            raise ValueError("fill_id must be a nonblank string")
        if not isinstance(instrument, str) or not instrument.strip():
            raise ValueError("instrument must be a nonblank string")
        if type(quantity) is not int or quantity <= 0:
            raise ValueError("quantity must be a positive integer")
        price_value = _number(price, "price", positive=True)
        fee_value = _number(fees, "fees")
        try:
            direction = Side(side)
        except (ValueError, TypeError) as exc:
            raise ValueError("side must be BUY or SELL") from exc
        payload = (instrument, direction, quantity, price_value, fee_value)
        if fill_id in self._fills:
            if self._fills[fill_id] != payload:
                raise ValueError("conflicting payload for existing fill_id")
            return False
        position = self._positions.get(instrument, Position(0, Decimal("0")))
        if direction == Side.SELL and quantity > position.quantity:
            raise ValueError("insufficient position; short selling is unavailable")
        try:
            turnover = price_value * quantity
            if direction == Side.BUY:
                new_quantity = position.quantity + quantity
                average = (position.average_cost * position.quantity + turnover) / new_quantity
                new_cash = self._cash - turnover - fee_value
                realized = self._realized_pnl
            else:
                new_quantity = position.quantity - quantity
                average = position.average_cost
                new_cash = self._cash + turnover - fee_value
                realized = self._realized_pnl + (price_value - average) * quantity
            total_fees = self._total_fees + fee_value
            if not all(value.is_finite() for value in (new_cash, average, realized, total_fees)):
                raise ValueError("fill exceeds Decimal arithmetic capacity")
            if new_cash < 0:
                raise ValueError("insufficient cash including fees")
        except DecimalException as exc:
            raise ValueError("fill exceeds Decimal arithmetic capacity") from exc

        # Commit only after payload, funding, holdings and arithmetic all validate.
        self._cash = new_cash
        self._realized_pnl = realized
        self._total_fees = total_fees
        if new_quantity:
            self._positions[instrument] = Position(new_quantity, average)
        else:
            self._positions.pop(instrument, None)
        self._fills[fill_id] = payload
        return True

    def _marks(self, marks: dict[str, Number]) -> dict[str, Decimal]:
        prices = {}
        for instrument in self._positions:
            if instrument not in marks:
                raise ValueError(f"missing mark for open holding {instrument}")
            prices[instrument] = _number(marks[instrument], f"mark for {instrument}")
        return prices

    def nav(self, marks: dict[str, Number]) -> Decimal:
        """Cash plus open positions at finite, nonnegative marks; never liquidates."""
        prices = self._marks(marks)
        try:
            value = self._cash + sum(
                (
                    prices[instrument] * position.quantity
                    for instrument, position in self._positions.items()
                ),
                Decimal("0"),
            )
        except DecimalException as exc:
            raise ValueError("valuation exceeds Decimal arithmetic capacity") from exc
        if not value.is_finite():
            raise ValueError("valuation exceeds Decimal arithmetic capacity")
        return value

    def unrealized_pnl(self, marks: dict[str, Number]) -> Decimal:
        """Gross mark-to-average P&L; fees remain in total_fees, not cost basis."""
        prices = self._marks(marks)
        try:
            value = sum(
                (
                    (prices[instrument] - position.average_cost) * position.quantity
                    for instrument, position in self._positions.items()
                ),
                Decimal("0"),
            )
        except DecimalException as exc:
            raise ValueError("valuation exceeds Decimal arithmetic capacity") from exc
        if not value.is_finite():
            raise ValueError("valuation exceeds Decimal arithmetic capacity")
        return value
