"""Paper order and fill records for local execution simulation."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from quantum.execution.models import Order, Side


@dataclass
class PaperOrder:
    """Tracks order lifecycle within the paper broker. Always carries a PAPER: prefix."""

    paper_order_id: str
    order: Order
    submission_time: datetime
    status: str = "ACKNOWLEDGED"
    filled_quantity: int = 0
    remaining_quantity: int = 0
    cumulative_notional: Decimal = Decimal("0")
    total_fees: Decimal = Decimal("0")
    rejection_reason: str | None = None

    def __post_init__(self):
        if not self.paper_order_id.startswith("PAPER:"):
            raise ValueError("All paper orders must carry a PAPER: identifier prefix")
        if self.remaining_quantity == 0 and self.filled_quantity == 0:
            self.remaining_quantity = self.order.quantity

    @property
    def average_fill_price(self) -> Decimal | None:
        if self.filled_quantity == 0:
            return None
        return self.cumulative_notional / Decimal(str(self.filled_quantity))

    @property
    def is_active(self) -> bool:
        return self.status in {"ACKNOWLEDGED", "PARTIALLY_FILLED"}


@dataclass(frozen=True)
class PaperFill:
    """Record of a simulated execution against local paper market data."""

    fill_id: str
    paper_order_id: str
    instrument: str
    side: Side
    quantity: int
    fill_price: Decimal
    reference_price: Decimal
    slippage: Decimal
    fee: Decimal
    fill_ts: datetime
    execution_policy: str = "BID_ASK_CROSSING"
    model_evidence: str = "PAPER_SIMULATION"

    def __post_init__(self):
        if not self.fill_id.startswith("FILL:PAPER:"):
            raise ValueError("fill_id must start with FILL:PAPER:")
        if self.quantity <= 0:
            raise ValueError("fill quantity must be positive")
        if self.fill_price <= 0:
            raise ValueError("fill price must be positive")
