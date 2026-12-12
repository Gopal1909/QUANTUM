"""Mandatory simulation risk checks. Strategies are never given this object."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from quantum.execution.models import Order, Side


def _number(value) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("boolean is not a financial value")
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError("nonfinite financial value")
    return number


class RiskLimits(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    max_order_quantity: int = Field(default=10000, gt=0, strict=True)
    max_order_notional: float = Field(default=200000, gt=0)
    max_position_weight: float = Field(default=0.25, gt=0, le=1)
    max_gross_exposure: float = Field(default=0.9, gt=0, le=1)
    max_net_exposure: float = Field(default=0.9, gt=0, le=1)
    max_price_deviation: float = Field(default=0.05, ge=0, le=1)
    max_data_age_seconds: float = Field(default=60, gt=0)
    max_drawdown: float = Field(default=0.15, gt=0, lt=1)
    max_daily_loss: float = Field(default=0.03, gt=0, lt=1)
    restricted_instruments: tuple[str, ...] = ()


@dataclass(frozen=True)
class Reservation:
    order: Order
    remaining: int
    price: float | Decimal
    fees: float | Decimal


class RiskGate:
    def __init__(self, limits: RiskLimits):
        self.limits = RiskLimits.model_validate(limits.model_dump())
        self._halt_reason: str | None = None
        self._blocked_strategies: set[str] = set()
        self._peak: Decimal | None = None
        self._day = None
        self._day_start: Decimal | None = None
        self._last_observed: datetime | None = None
        self._previous_equity: Decimal | None = None

    @property
    def halted(self) -> bool:
        return self._halt_reason is not None

    def kill(self, reason: str = "KILL_SWITCH") -> None:
        if not reason.strip():
            raise ValueError("Kill reason cannot be blank")
        if self._halt_reason is None:
            self._halt_reason = reason

    def kill_strategy(self, strategy: str) -> None:
        self._blocked_strategies.add(strategy)

    def manual_reset(self, approved_by: str) -> None:
        if not isinstance(approved_by, str) or not approved_by.strip():
            raise ValueError("Explicit manual approval identity is required")
        self._halt_reason = None
        self._blocked_strategies.clear()
        self._peak = self._day_start = self._last_observed = None
        self._previous_equity = None
        self._day = None

    def observe(self, equity, now: datetime) -> None:
        amount = _number(equity)
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Risk observation must be timezone aware")
        if self._last_observed is not None and now < self._last_observed:
            raise ValueError("Risk observations must be chronological")
        self._last_observed = now
        if amount <= 0:
            self.kill("INSOLVENT")
            return
        day = now.astimezone(ZoneInfo("Asia/Kolkata")).date()
        if self._day != day:
            self._day, self._day_start = day, self._previous_equity or amount
        self._peak = max(self._peak or amount, amount)
        if amount / self._day_start - 1 <= -_number(self.limits.max_daily_loss):
            self.kill("DAILY_LOSS")
        if amount / self._peak - 1 <= -_number(self.limits.max_drawdown):
            self.kill("DRAWDOWN")
        self._previous_equity = amount

    def check(
        self,
        order: Order,
        *,
        price,
        fees,
        now: datetime,
        last_market_at: datetime,
        reference_price,
        cash,
        equity,
        positions: dict[str, int],
        marks: dict,
        pending: tuple[Reservation, ...] = (),
    ) -> str | None:
        """Conservatively reserve buys; do not net unfilled sells against risk."""
        if self.halted:
            return self._halt_reason
        if order.strategy in self._blocked_strategies:
            return "STRATEGY_KILL"
        try:
            order = Order.model_validate(order.model_dump())
            price, fees, cash, equity, reference = map(
                _number, (price, fees, cash, equity, reference_price)
            )
            if min(price, equity, reference) <= 0 or fees < 0 or cash < 0:
                return "INVALID_STATE"
            if now.tzinfo is None or last_market_at.tzinfo is None:
                return "INVALID_STATE"
            if last_market_at > now or order.submitted_at > now:
                return "FUTURE_DATA"
            if (now - last_market_at).total_seconds() > self.limits.max_data_age_seconds:
                return "STALE_DATA"
            if any(type(q) is not int or q < 0 for q in positions.values()):
                return "INVALID_STATE"
            required = (
                {order.instrument}
                | {key for key, q in positions.items() if q > 0}
                | {r.order.instrument for r in pending}
            )
            if any(key not in marks for key in required):
                return "MISSING_MARK"
            prices = {key: _number(marks[key]) for key in required}
            if any(value <= 0 for value in prices.values()):
                return "INVALID_STATE"
            if order.instrument in self.limits.restricted_instruments:
                return "RESTRICTED_INSTRUMENT"
            if order.quantity > self.limits.max_order_quantity:
                return "ORDER_QUANTITY"
            if price * order.quantity > _number(self.limits.max_order_notional):
                return "ORDER_NOTIONAL"
            if abs(price / reference - 1) > _number(self.limits.max_price_deviation):
                return "PRICE_DEVIATION"
            buy_cash = Decimal(0)
            pending_nav_cost = Decimal(0)
            additions: dict[str, Decimal] = {}
            sells: dict[str, int] = {}
            for item in pending:
                if item.order.order_id == order.order_id:
                    return "DUPLICATE_ORDER"
                reserve_price, reserve_fees = _number(item.price), _number(item.fees)
                if (
                    type(item.remaining) is not int
                    or not 0 < item.remaining <= item.order.quantity
                    or reserve_price <= 0
                    or reserve_fees < 0
                ):
                    return "INVALID_STATE"
                sign = 1 if item.order.side == Side.BUY else -1
                pending_nav_cost += reserve_fees + max(
                    Decimal(0),
                    sign * item.remaining * (reserve_price - prices[item.order.instrument]),
                )
                if item.order.side == Side.BUY:
                    buy_cash += item.remaining * reserve_price + reserve_fees
                    additions[item.order.instrument] = additions.get(
                        item.order.instrument, Decimal(0)
                    ) + item.remaining * max(reserve_price, prices[item.order.instrument])
                else:
                    sells[item.order.instrument] = (
                        sells.get(item.order.instrument, 0) + item.remaining
                    )
            if order.side == Side.SELL:
                if order.quantity + sells.get(order.instrument, 0) > positions.get(
                    order.instrument, 0
                ):
                    return "POSITION"
                # A confirmed sale can pay its own charges, but its unfilled
                # proceeds never fund a different order.
                if cash + price * order.quantity < fees:
                    return "CASH"
                return None
            if price * order.quantity + fees + buy_cash > cash:
                return "CASH"
            exposures = {
                key: q * prices[key] + additions.get(key, Decimal(0))
                for key, q in positions.items()
                if q > 0
            }
            for key, value in additions.items():
                if key not in exposures:
                    exposures[key] = value
            exposures[order.instrument] = exposures.get(
                order.instrument, Decimal(0)
            ) + order.quantity * max(price, prices[order.instrument])
            # Value the proposed account at current marks, after execution costs.
            # Pending orders reserve downside only: their unfilled gains are not capital.
            projected_nav = (
                equity
                - fees
                - order.quantity * (price - prices[order.instrument])
                - pending_nav_cost
            )
            if projected_nav <= 0:
                return "INVALID_STATE"
            if any(
                value / projected_nav > _number(self.limits.max_position_weight)
                for value in exposures.values()
            ):
                return "POSITION_EXPOSURE"
            gross = sum(exposures.values(), Decimal(0)) / projected_nav
            if gross > _number(self.limits.max_gross_exposure):
                return "GROSS_EXPOSURE"
            if gross > _number(self.limits.max_net_exposure):
                return "NET_EXPOSURE"
        except (ValueError, TypeError, AttributeError, InvalidOperation, KeyError, OverflowError):
            return "INVALID_STATE"
        return None
