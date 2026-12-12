"""Event-driven local paper broker enforcing funded long-only execution and cost schedules."""

from datetime import datetime, timedelta
from decimal import Decimal

from quantum.execution.costs import CostSchedule
from quantum.execution.models import Order, Side
from quantum.paper.broker.execution import simulate_execution
from quantum.paper.broker.orders import PaperFill, PaperOrder
from quantum.paper.feed.models import MarketEvent


class PaperBroker:
    """Local simulated broker for paper trading.

    All execution is local and synthetic. Live order submission is structurally unavailable.
    """

    def __init__(
        self,
        initial_cash: Decimal,
        cost_schedule: CostSchedule,
        execution_latency_ms: int = 5,
        slippage_bps: Decimal = Decimal("0"),
        max_participation: float = 1.0,
    ):
        if initial_cash <= 0:
            raise ValueError("initial_cash must be strictly positive")
        if not isinstance(cost_schedule, CostSchedule):
            raise ValueError("cost_schedule must be a CostSchedule instance")

        self.initial_cash = initial_cash
        self.cash = initial_cash
        self.cost_schedule = cost_schedule
        self.latency = timedelta(milliseconds=execution_latency_ms)
        self.slippage_bps = slippage_bps
        self.max_participation = max_participation

        self.positions: dict[str, int] = {}
        self.cost_basis: dict[str, Decimal] = {}
        self.realized_pnl = Decimal("0")
        self.total_fees = Decimal("0")

        self.open_orders: dict[str, PaperOrder] = {}
        self.order_history: list[PaperOrder] = []
        self.fills: list[PaperFill] = []
        self._seq = 0

    def submit_order(self, order: Order, submission_time: datetime) -> PaperOrder:
        """Submit a new order to the paper broker."""
        if not isinstance(order, Order):
            raise ValueError("order must be an Order instance")
        if submission_time.tzinfo is None:
            raise ValueError("submission_time must be timezone-aware")

        self._seq += 1
        paper_id = f"PAPER:ORD:{self._seq:06d}"

        paper_order = PaperOrder(
            paper_order_id=paper_id,
            order=order,
            submission_time=submission_time,
            status="ACKNOWLEDGED",
        )

        self.open_orders[paper_id] = paper_order
        self.order_history.append(paper_order)
        return paper_order

    def cancel_order(self, paper_order_id: str, cancel_time: datetime) -> bool:
        """Cancel an open paper order."""
        if paper_order_id in self.open_orders:
            p_ord = self.open_orders.pop(paper_order_id)
            p_ord.status = "CANCELLED"
            return True
        return False

    def on_market_event(self, event: MarketEvent) -> list[PaperFill]:
        """Process an incoming market quote/trade and match against open paper orders."""
        executed_fills = []

        for paper_id, paper_order in list(self.open_orders.items()):
            sim_result = simulate_execution(
                paper_order=paper_order,
                event=event,
                latency=self.latency,
                slippage_bps=self.slippage_bps,
                max_participation=self.max_participation,
            )
            if sim_result is None:
                continue

            fill_qty, fill_px, slippage = sim_result
            order = paper_order.order
            instrument = str(order.instrument)
            notional = Decimal(str(fill_qty)) * fill_px

            # Compute fees using cost schedule
            fee = self.cost_schedule.charges(
                quantity=fill_qty,
                price=fill_px,
                side=order.side,
                when=event.received_ts,
            )["total"]

            # Check long-only funding & holdings
            if order.side == Side.BUY:
                if self.cash < notional + fee:
                    paper_order.status = "REJECTED"
                    paper_order.rejection_reason = "Insufficient cash for buy execution"
                    self.open_orders.pop(paper_id, None)
                    continue

                self.cash -= notional + fee
                self.positions[instrument] = self.positions.get(instrument, 0) + fill_qty
                self.cost_basis[instrument] = (
                    self.cost_basis.get(instrument, Decimal("0")) + notional
                )
            else:  # Side.SELL
                current_pos = self.positions.get(instrument, 0)
                if current_pos < fill_qty:
                    paper_order.status = "REJECTED"
                    paper_order.rejection_reason = "Insufficient holdings to sell"
                    self.open_orders.pop(paper_id, None)
                    continue

                if self.cash + notional < fee:
                    paper_order.status = "REJECTED"
                    paper_order.rejection_reason = "Sell execution fees exceed proceeds plus cash"
                    self.open_orders.pop(paper_id, None)
                    continue

                # Remove proportional cost basis
                current_basis = self.cost_basis.get(instrument, Decimal("0"))
                removed_basis = (
                    current_basis
                    if fill_qty == current_pos
                    else (current_basis * Decimal(str(fill_qty)) / Decimal(str(current_pos)))
                )
                realized = notional - removed_basis
                self.realized_pnl += realized

                self.cash += notional - fee
                self.positions[instrument] = current_pos - fill_qty
                self.cost_basis[instrument] = current_basis - removed_basis

            self.total_fees += fee

            fill = PaperFill(
                fill_id=f"FILL:PAPER:{len(self.fills) + 1:06d}",
                paper_order_id=paper_id,
                instrument=instrument,
                side=order.side,
                quantity=fill_qty,
                fill_price=fill_px,
                reference_price=event.mid_price if hasattr(event, "mid_price") else fill_px,
                slippage=slippage,
                fee=fee,
                fill_ts=event.received_ts,
            )

            self.fills.append(fill)
            executed_fills.append(fill)

            # Update paper order progress
            paper_order.filled_quantity += fill_qty
            paper_order.remaining_quantity -= fill_qty
            paper_order.cumulative_notional += notional
            paper_order.total_fees += fee

            if paper_order.remaining_quantity == 0:
                paper_order.status = "FILLED"
                self.open_orders.pop(paper_id, None)
            else:
                paper_order.status = "PARTIALLY_FILLED"

        return executed_fills

    def get_position(self, instrument: str) -> int:
        return self.positions.get(instrument, 0)

    def get_nav(self, current_prices: dict[str, Decimal]) -> Decimal:
        holdings_value = Decimal("0")
        for inst, qty in self.positions.items():
            if qty > 0:
                if inst not in current_prices:
                    raise ValueError(f"Cannot calculate NAV: unquoted held position in {inst}")
                holdings_value += Decimal(str(qty)) * current_prices[inst]
        return self.cash + holdings_value
