"""Deterministic completed-bar execution research, NOT exchange/order-book emulation.

Orders can fill only at a later completed close, never an elapsed historical open.
This avoids inventing intrabar paths; it is a deliberately coarse simulator.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from quantum.data import DataBatch, validate_bars
from quantum.execution.models import Order, OrderStatus, OrderType, Side
from quantum.research.features import require_research_frame
from quantum.risk.engine import Reservation, RiskGate, RiskLimits
from quantum.strategies.base import MarketBar, Strategy, StrategyContext


class SimulationConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    mode: Literal["BACKTEST"] = "BACKTEST"
    initial_cash: float = Field(default=1_000_000, gt=0)
    participation_rate: float = Field(default=0.05, gt=0, le=1)
    half_spread_bps: float = Field(default=2, ge=0, le=1000)
    slippage_bps: float = Field(default=1, ge=0, le=1000)
    impact_bps: float = Field(default=2, ge=0, le=1000)
    delay_bars: int = Field(default=1, ge=1, strict=True)


@dataclass
class _Ticket:
    order: Order
    remaining: int
    reference: float
    accepted_event: int
    status: OrderStatus = OrderStatus.ACKNOWLEDGED
    triggered: bool = False


class BacktestEngine:
    """Single-use in-process simulator; no transport, broker or live interface."""

    def __init__(self, config: SimulationConfig, costs, limits: RiskLimits):
        from quantum.execution.costs import CostSchedule
        from quantum.portfolio.accounting import Account

        self.config = SimulationConfig.model_validate(config.model_dump())
        self.costs = CostSchedule.model_validate(costs.model_dump())
        self._risk = RiskGate(limits)
        self.account = Account(config.initial_cash)
        self._connected = True
        self._used = False
        self._tickets: dict[str, _Ticket] = {}
        self._marks: dict[str, float] = {}
        self._market_times: dict[str, datetime] = {}
        self._event_index = 0
        self._events: list[dict] = []
        self._fills: list[dict] = []
        self._snapshots: list[dict] = []
        self._slippage = Decimal(0)
        self._strategy: Strategy | None = None
        self._now: datetime | None = None
        self._risk_notified = False

    def kill(self, reason: str = "KILL_SWITCH") -> None:
        self._risk.kill(reason)
        self._cancel_all(reason)

    def kill_strategy(self, strategy: str) -> None:
        self._risk.kill_strategy(strategy)
        self._cancel_all("STRATEGY_KILL", strategy=strategy)

    def disconnect(self) -> None:
        self._connected = False
        self.kill("BROKER_DISCONNECTED")

    def _active(self) -> list[_Ticket]:
        return [
            ticket
            for ticket in self._tickets.values()
            if ticket.remaining > 0
            and ticket.status in {OrderStatus.ACKNOWLEDGED, OrderStatus.PARTIALLY_FILLED}
        ]

    def _transition(
        self, ticket: _Ticket, status: OrderStatus, reason: str = "", *, notify: bool = True
    ) -> dict:
        ticket.status = status
        event = {
            "timestamp": self._now.isoformat() if self._now else None,
            "order_id": ticket.order.order_id,
            "status": status.value,
            "remaining": ticket.remaining,
            "reason": reason,
        }
        self._events.append(event)
        if self._strategy and notify:
            self._strategy.on_order_update(dict(event))
        return event

    def _cancel_all(self, reason: str, *, strategy: str | None = None) -> None:
        # Commit every terminal state before invoking untrusted/reentrant callbacks.
        events = [
            self._transition(ticket, OrderStatus.CANCELLED, reason, notify=False)
            for ticket in self._active()
            if strategy is None or ticket.order.strategy == strategy
        ]
        listener = self._strategy
        if listener is not None:
            self._dispatch_callbacks(
                lambda event=event: listener.on_order_update(dict(event)) for event in events
            )

    @staticmethod
    def _dispatch_callbacks(callbacks) -> None:
        """Attempt all notifications/cleanup without replacing the first failure."""
        errors: list[BaseException] = []
        for callback in callbacks:
            try:
                callback()
            except BaseException as error:
                errors.append(error)
        if errors:
            for error in errors[1:]:
                errors[0].add_note(f"Additional callback failure: {error!r}")
            raise errors[0]

    def _notify_risk_circuit(self) -> None:
        if not self._risk.halted or self._risk_notified:
            return
        strategy, now = self._strategy, self._now
        assert strategy is not None and now is not None
        self._risk_notified = True
        self._dispatch_callbacks(
            (
                lambda: self._cancel_all("RISK_CIRCUIT"),
                lambda: strategy.on_risk_event(
                    {"timestamp": now.isoformat(), "reason": "RISK_CIRCUIT"}
                ),
            )
        )

    def _reservations(self, excluding: str | None = None) -> tuple[Reservation, ...]:
        reservations = []
        for ticket in self._active():
            if ticket.order.order_id == excluding:
                continue
            price = max(ticket.reference, self._marks[ticket.order.instrument])
            if ticket.order.side == Side.BUY:
                price = max(price, ticket.order.limit_price or 0, ticket.order.stop_price or 0)
            fees = self.costs.charges(ticket.remaining, price, ticket.order.side, self._now)[
                "total"
            ]
            reservations.append(Reservation(ticket.order, ticket.remaining, price, fees))
        return tuple(reservations)

    def _check(self, ticket: _Ticket, price, fees) -> str | None:
        order = Order.model_validate({**ticket.order.model_dump(), "quantity": ticket.remaining})
        return self._risk.check(
            order,
            price=price,
            fees=fees,
            now=self._now,
            last_market_at=self._market_times[order.instrument],
            reference_price=ticket.reference,
            cash=self.account.cash,
            equity=self.account.nav(self._marks),
            positions=self.account.quantities(),
            marks=self._marks,
            pending=self._reservations(excluding=order.order_id),
        )

    def _submit(self, order: Order) -> None:
        strategy = self._strategy
        assert strategy is not None and self._now is not None
        order = Order.model_validate(order.model_dump())
        if order.order_id in self._tickets:
            event = {
                "timestamp": self._now.isoformat(),
                "order_id": order.order_id,
                "status": "REJECTED",
                "reason": "DUPLICATE_ORDER",
            }
            self._events.append(event)
            strategy.on_order_update(dict(event))
            return
        ticket = _Ticket(
            order, order.quantity, self._marks.get(order.instrument, 0), self._event_index
        )
        self._tickets[order.order_id] = ticket
        self._events.append(
            {
                "timestamp": self._now.isoformat(),
                "order_id": order.order_id,
                "status": "SUBMITTED",
                "reason": "",
            }
        )
        reason = None
        if order.strategy != strategy.name:
            reason = "STRATEGY_ID_MISMATCH"
        elif order.instrument not in self._marks:
            reason = "UNKNOWN_INSTRUMENT"
        elif order.submitted_at != self._now:
            reason = "INVALID_SUBMISSION_TIME"
        elif not self._connected:
            reason = "BROKER_DISCONNECTED"
        elif any(
            other is not ticket
            and other.order.instrument == order.instrument
            and other.order.strategy == order.strategy
            for other in self._active()
        ):
            reason = "PENDING_ORDER_EXISTS"
        else:
            price = ticket.reference
            if order.side == Side.BUY:
                price = max(price, order.limit_price or 0, order.stop_price or 0)
            fees = self.costs.charges(order.quantity, price, order.side, self._now)["total"]
            reason = self._check(ticket, price, fees)
        self._transition(
            ticket, OrderStatus.REJECTED if reason else OrderStatus.ACKNOWLEDGED, reason or ""
        )

    def _execute(self, bars: dict[str, MarketBar]) -> None:
        strategy = self._strategy
        assert strategy is not None
        budgets = {
            key: int(Decimal(str(bar.volume)) * Decimal(str(self.config.participation_rate)))
            for key, bar in bars.items()
        }
        for ticket in self._active():
            order = ticket.order
            if (
                order.instrument not in bars
                or self._event_index - ticket.accepted_event < self.config.delay_bars
            ):
                continue
            if order.submitted_at >= self._now:
                continue
            bar = bars[order.instrument]
            close = Decimal(str(bar.close))
            if order.order_type == OrderType.STOP and not ticket.triggered:
                ticket.triggered = (
                    bar.close >= order.stop_price
                    if order.side == Side.BUY
                    else bar.close <= order.stop_price
                )
                if not ticket.triggered:
                    continue
            if not budgets[order.instrument]:
                continue
            quantity = min(ticket.remaining, budgets[order.instrument])
            bps = Decimal(str(self.config.half_spread_bps + self.config.slippage_bps)) + Decimal(
                str(self.config.impact_bps)
            ) * Decimal(quantity) / Decimal(max(1, bar.volume))
            sign = 1 if order.side == Side.BUY else -1
            price = (close * (1 + sign * bps / 10000)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if price <= 0:
                self._transition(ticket, OrderStatus.REJECTED, "INVALID_EXECUTION_PRICE")
                continue
            if order.order_type == OrderType.LIMIT and (
                (order.side == Side.BUY and price > Decimal(str(order.limit_price)))
                or (order.side == Side.SELL and price < Decimal(str(order.limit_price)))
            ):
                continue
            all_fees = self.costs.charges(ticket.remaining, price, order.side, self._now)["total"]
            reason = self._check(ticket, price, all_fees)
            if reason:
                self._transition(ticket, OrderStatus.REJECTED, reason)
                continue
            fees = self.costs.charges(quantity, price, order.side, self._now)["total"]
            fill_id = f"fill-{len(self._fills) + 1:08d}"
            self.account.apply_fill(
                fill_id, order.instrument, order.side, quantity, price, fees=fees
            )
            self._slippage += sign * (price - close) * quantity
            fill = {
                "fill_id": fill_id,
                "order_id": order.order_id,
                "timestamp": self._now.isoformat(),
                "instrument": order.instrument,
                "side": order.side.value,
                "quantity": quantity,
                "price": float(price),
                "fees": float(fees),
                "fill_class": "SIMULATED_COMPLETED_BAR",
            }
            self._fills.append(fill)
            budgets[order.instrument] -= quantity
            ticket.remaining -= quantity
            event = self._transition(
                ticket,
                OrderStatus.FILLED if ticket.remaining == 0 else OrderStatus.PARTIALLY_FILLED,
                notify=False,
            )
            self._risk.observe(self.account.nav(self._marks), self._now)
            self._dispatch_callbacks(
                (
                    lambda fill=fill: strategy.on_fill(dict(fill)),
                    lambda event=event: strategy.on_order_update(dict(event)),
                    self._notify_risk_circuit,
                )
            )
            if self._risk.halted:
                break

    def run(self, batch: DataBatch, strategy: Strategy) -> dict:
        if self._used:
            raise RuntimeError("Backtest engines are single-use")
        quality = validate_bars(batch)
        if not quality.valid:
            raise ValueError(f"Invalid data: {quality.errors}")
        require_research_frame(batch.frame)
        if batch.provenance.price_basis != "raw":
            raise ValueError("Adjusted research prices are not historical executable cash prices")
        expected = set(batch.frame.timestamp.unique())
        if any(
            set(group.timestamp) != expected
            for _, group in batch.frame.groupby("instrument", sort=False)
        ):
            raise ValueError(
                "Synchronized session schedule required; missing symbol bars are not silently marked stale"
            )
        self._used = True
        self._strategy = strategy
        frame = batch.frame.copy(deep=True).sort_values(["timestamp", "instrument"])
        first = frame.timestamp.min().to_pydatetime()
        self._risk.observe(self.account.cash, first)
        failure: BaseException | None = None
        try:
            strategy.initialize(
                StrategyContext(first, float(self.account.cash), float(self.account.cash), {})
            )
            for instant, group in frame.groupby("timestamp", sort=True):
                self._now = instant.to_pydatetime()
                self._event_index += 1
                bars = {
                    row["instrument"]: MarketBar.model_validate(row)
                    for row in group.to_dict("records")
                }
                for key, bar in bars.items():
                    self._marks[key] = bar.close
                    self._market_times[key] = self._now
                self._risk.observe(self.account.nav(self._marks), self._now)
                if self._risk.halted:
                    self._notify_risk_circuit()
                else:
                    self._execute(bars)
                for bar in bars.values():
                    strategy.on_market_data(bar)
                context = StrategyContext(
                    self._now,
                    float(self.account.cash),
                    float(self.account.nav(self._marks)),
                    self.account.quantities(),
                )
                for order in strategy.generate_orders(strategy.generate_signals(context), context):
                    self._submit(order)
                self._snapshots.append(
                    {
                        "timestamp": self._now.isoformat(),
                        "equity": float(self.account.nav(self._marks)),
                        "cash": float(self.account.cash),
                        "gross_exposure": float(self.account.nav(self._marks) - self.account.cash),
                    }
                )
            self._cancel_all("END_OF_DATA")
        except BaseException as error:
            failure = error
            try:
                self._cancel_all("CALLBACK_OR_ENGINE_FAILURE")
            except BaseException as cleanup_error:
                error.add_note(f"Cancellation callback failure during cleanup: {cleanup_error!r}")
            raise
        finally:
            try:
                strategy.shutdown()
            except BaseException as shutdown_error:
                if failure is None:
                    raise
                failure.add_note(f"Shutdown failure during cleanup: {shutdown_error!r}")
        nav = self.account.nav(self._marks)
        gross = self.account.realized_pnl + self.account.unrealized_pnl(self._marks)
        return {
            "result_class": "SYNTHETIC_SIMULATION"
            if batch.provenance.synthetic
            else "HISTORICAL_BACKTEST",
            "execution_model": "NEXT_COMPLETED_CLOSE_NO_INTRABAR_PATH",
            "initial_cash": float(self.account.initial_cash),
            "initial_timestamp": first.isoformat(),
            "final_equity": float(nav),
            "cash": float(self.account.cash),
            "positions": self.account.quantities(),
            "gross_pnl": float(gross),
            "net_pnl": float(nav - self.account.initial_cash),
            "transaction_costs": float(self.account.total_fees),
            "slippage_cost": float(self._slippage),
            "realized_pnl": float(self.account.realized_pnl),
            "unrealized_pnl": float(self.account.unrealized_pnl(self._marks)),
            "cost_schedule": self.costs.model_dump(mode="json"),
            "risk_limits": self._risk.limits.model_dump(mode="json"),
            "fills": self._fills,
            "orders": [
                {
                    **item.order.model_dump(mode="json"),
                    "remaining": item.remaining,
                    "status": item.status.value,
                }
                for item in self._tickets.values()
            ],
            "events": self._events,
            "equity_curve": self._snapshots,
            "limitations": [
                "Synthetic cost schedules are not Indian legal tax rates",
                "Completed-close volume participation is an approximation, not queue priority",
                "No margin, borrowing, shorting, financing, corporate actions or real orders",
                "Gross P&L includes simulated execution friction; net additionally deducts fees",
                "No automatic terminal liquidation; positions are marked not realized",
            ],
        }
