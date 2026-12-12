"""Paper trading engine orchestrating market data, risk controls, paper broker, and reconciliation."""

from datetime import datetime
from decimal import Decimal
from pathlib import Path

from quantum.execution.costs import CostSchedule
from quantum.execution.models import Order, Side
from quantum.paper.broker.broker import PaperBroker
from quantum.paper.broker.orders import PaperFill, PaperOrder
from quantum.paper.feed.models import MarketEvent, QuoteEvent
from quantum.paper.feed.quality import FeedQualityMonitor
from quantum.paper.reconciliation.engine import PaperReconciliationEngine, ReconciliationReport
from quantum.paper.recorder.recorder import MarketEventRecorder
from quantum.risk.engine import RiskLimits


class PaperTradingEngine:
    """Institutional paper trading orchestrator.

    Integrates streaming market data, pre-trade risk checks, local execution simulation,
    audit event recording, and independent reconciliation. Live execution is structurally unavailable.
    """

    def __init__(
        self,
        initial_cash: Decimal,
        cost_schedule: CostSchedule,
        risk_limits: RiskLimits,
        recorder_path: Path | None = None,
        execution_latency_ms: int = 5,
        max_stale_seconds: float = 5.0,
        slippage_bps: Decimal = Decimal("0"),
        max_participation: float = 1.0,
    ):
        self.initial_cash = initial_cash
        self.risk_limits = risk_limits
        self.broker = PaperBroker(
            initial_cash=initial_cash,
            cost_schedule=cost_schedule,
            execution_latency_ms=execution_latency_ms,
            slippage_bps=slippage_bps,
            max_participation=max_participation,
        )
        self.monitor = FeedQualityMonitor(max_stale_seconds=max_stale_seconds)
        self.reconciler = PaperReconciliationEngine()
        self.recorder = MarketEventRecorder(recorder_path) if recorder_path else None
        self.latest_prices: dict[str, Decimal] = {}
        self._strategy_suspended = False
        self._suspension_reason: str | None = None

    def process_event(self, event: MarketEvent) -> list[PaperFill]:
        """Process an incoming streaming market event."""
        # 1. Feed quality and staleness monitoring
        alert = self.monitor.observe(event)
        if alert is not None and self.monitor.status != "CONNECTED":
            self._strategy_suspended = True
            self._suspension_reason = f"Feed alert triggered: {alert.alert_type} - {alert.message}"

        # If crossed book or corrupted, reject matching and price caching
        if isinstance(event, QuoteEvent) and event.is_crossed:
            return []

        # 2. Update price cache
        if isinstance(event, QuoteEvent):
            self.latest_prices[event.instrument] = event.mid_price

        # 3. Record event to audit tape
        if self.recorder:
            self.recorder.record(event)

        # 4. Local execution matching against open orders
        fills = self.broker.on_market_event(event)

        return fills

    def submit_order(self, order: Order) -> PaperOrder:
        """Submit a candidate order after verifying feed health and mandatory pre-trade risk."""
        # 1. Guard against feeding orders when feed is unhealthy or suspended
        if self._strategy_suspended or not self.monitor.is_healthy(as_of=order.submitted_at):
            raise ValueError(
                f"Trading suspended due to feed conditions: {self._suspension_reason or 'Feed stale/unhealthy'}"
            )

        # 2. Pre-trade Risk Checks
        if order.quantity > self.risk_limits.max_order_quantity:
            raise ValueError(
                f"Order quantity {order.quantity} breaches max_order_quantity limit {self.risk_limits.max_order_quantity}"
            )

        inst = str(order.instrument)
        px = self.latest_prices.get(inst)
        if px is None and order.limit_price is not None:
            px = Decimal(str(order.limit_price))

        if px is None:
            raise ValueError(f"Cannot evaluate risk: missing price mark for {inst}")

        est_notional = Decimal(str(order.quantity)) * px
        if float(est_notional) > self.risk_limits.max_order_notional:
            raise ValueError(
                f"Order notional {est_notional} breaches max_order_notional limit {self.risk_limits.max_order_notional}"
            )

        # Evaluate projected position weight and gross exposure against current NAV
        current_nav = (
            self.broker.get_nav(self.latest_prices) if self.latest_prices else self.broker.cash
        )
        if current_nav > 0:
            current_qty = self.broker.get_position(inst)
            projected_qty = (
                current_qty + order.quantity
                if order.side == Side.BUY
                else max(0, current_qty - order.quantity)
            )
            projected_pos_notional = Decimal(str(projected_qty)) * px
            projected_pos_weight = float(projected_pos_notional / current_nav)

            if projected_pos_weight > self.risk_limits.max_position_weight:
                raise ValueError(
                    f"Risk limit breached: projected position weight {projected_pos_weight:.4f} "
                    f"exceeds max_position_weight limit {self.risk_limits.max_position_weight}"
                )

        # 3. Submit to local paper broker
        return self.broker.submit_order(order, submission_time=order.submitted_at)

    def cancel_order(self, paper_order_id: str, cancel_time: datetime) -> bool:
        return self.broker.cancel_order(paper_order_id, cancel_time)

    def cancel_all_orders(self, cancel_time: datetime | None = None) -> int:
        """Cancel all open orders across all instruments."""
        ts = cancel_time or datetime.now()
        cancelled_count = 0
        for p_id in list(self.broker.open_orders.keys()):
            if self.broker.cancel_order(p_id, ts):
                cancelled_count += 1
        return cancelled_count

    def trigger_kill_switch(self, reason: str, when: datetime | None = None) -> int:
        """Emergency kill switch: suspends trading and cancels all open orders."""
        self._strategy_suspended = True
        self._suspension_reason = f"Kill switch triggered: {reason}"
        return self.cancel_all_orders(cancel_time=when)

    def close(self) -> None:
        """Close resources such as the event recorder file handle."""
        if self.recorder:
            self.recorder.close()

    def __enter__(self) -> "PaperTradingEngine":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def reconcile(self) -> ReconciliationReport:
        return self.reconciler.reconcile(self.broker, current_prices=self.latest_prices)

    def generate_report(self) -> dict:
        recon = self.reconcile()
        now = self.monitor.last_received_ts or datetime.now()
        nav = self.broker.get_nav(self.latest_prices)

        return {
            "initial_cash": self.initial_cash,
            "cash": self.broker.cash,
            "nav": nav,
            "realized_pnl": self.broker.realized_pnl,
            "total_fees": self.broker.total_fees,
            "positions": dict(self.broker.positions),
            "open_orders_count": len(self.broker.open_orders),
            "orders_count": len(self.broker.order_history),
            "fills_count": len(self.broker.fills),
            "is_reconciled": recon.is_reconciled,
            "discrepancies": recon.discrepancies,
            "feed_healthy": self.monitor.is_healthy(now),
            "strategy_suspended": self._strategy_suspended,
            "suspension_reason": self._suspension_reason,
            "evidence_class": "REAL_FEED_PAPER_TRADING",
            "live_execution": "UNAVAILABLE",
        }
