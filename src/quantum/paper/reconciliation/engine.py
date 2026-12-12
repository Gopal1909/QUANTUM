"""Independent reconciliation engine verifying paper trading order, fill, position, and cash invariants."""

from dataclasses import dataclass
from decimal import Decimal

from quantum.execution.models import Side
from quantum.paper.broker.broker import PaperBroker


@dataclass(frozen=True)
class ReconciliationReport:
    is_reconciled: bool
    discrepancy_count: int
    discrepancies: tuple[str, ...]
    total_orders_verified: int
    total_fills_verified: int
    cash_discrepancy: Decimal
    fee_discrepancy: Decimal
    position_discrepancies: dict[str, int]
    nav_discrepancy: Decimal = Decimal("0")


class PaperReconciliationEngine:
    """Independently audits the paper broker's state against immutable order and fill logs."""

    def reconcile(
        self,
        broker: PaperBroker,
        current_prices: dict[str, Decimal] | None = None,
    ) -> ReconciliationReport:
        discrepancies = []

        # 1. Verify Order Quantity Invariants
        order_fill_map: dict[str, list] = {}
        for fill in broker.fills:
            order_fill_map.setdefault(fill.paper_order_id, []).append(fill)

        total_orders = len(broker.order_history)
        total_fills = len(broker.fills)

        for p_ord in broker.order_history:
            fills = order_fill_map.get(p_ord.paper_order_id, [])
            total_filled_from_fills = sum(f.quantity for f in fills)

            if total_filled_from_fills != p_ord.filled_quantity:
                discrepancies.append(
                    f"Order {p_ord.paper_order_id} filled_quantity ({p_ord.filled_quantity}) "
                    f"does not match sum of fill logs ({total_filled_from_fills})"
                )

            if p_ord.status == "FILLED":
                if p_ord.remaining_quantity != 0 or p_ord.filled_quantity != p_ord.order.quantity:
                    discrepancies.append(
                        f"Order {p_ord.paper_order_id} marked FILLED but quantity conservation violated: "
                        f"filled {p_ord.filled_quantity} != order quantity {p_ord.order.quantity} or remaining != 0"
                    )
            elif p_ord.status in {"ACKNOWLEDGED", "PARTIALLY_FILLED", "CANCELLED"}:
                if p_ord.filled_quantity + p_ord.remaining_quantity != p_ord.order.quantity:
                    discrepancies.append(
                        f"Order {p_ord.paper_order_id} conservation error: "
                        f"filled ({p_ord.filled_quantity}) + remaining ({p_ord.remaining_quantity}) != total ({p_ord.order.quantity})"
                    )
            elif p_ord.status == "REJECTED":
                if p_ord.filled_quantity != 0:
                    discrepancies.append(
                        f"Order {p_ord.paper_order_id} marked REJECTED but has non-zero filled_quantity {p_ord.filled_quantity}"
                    )

        # 2. Verify Position Conservation
        reconstructed_positions: dict[str, int] = {}
        for fill in broker.fills:
            inst = fill.instrument
            delta = fill.quantity if fill.side == Side.BUY else -fill.quantity
            reconstructed_positions[inst] = reconstructed_positions.get(inst, 0) + delta

        position_discrepancies = {}
        all_instruments = set(broker.positions.keys()).union(reconstructed_positions.keys())
        for inst in all_instruments:
            actual_pos = broker.positions.get(inst, 0)
            expected_pos = reconstructed_positions.get(inst, 0)
            if actual_pos != expected_pos:
                diff = actual_pos - expected_pos
                position_discrepancies[inst] = diff
                discrepancies.append(
                    f"Position discrepancy on {inst}: broker holds {actual_pos}, fill logs expect {expected_pos}"
                )

        # 3. Verify Cash and Fee Conservation
        expected_cash = broker.initial_cash
        expected_fees = Decimal("0")

        for fill in broker.fills:
            notional = Decimal(str(fill.quantity)) * fill.fill_price
            fee = fill.fee
            expected_fees += fee
            if fill.side == Side.BUY:
                expected_cash -= notional + fee
            else:
                expected_cash += notional - fee

        cash_diff = broker.cash - expected_cash
        if cash_diff != Decimal("0"):
            discrepancies.append(
                f"Cash ledger discrepancy: broker has {broker.cash}, fill logs reconstruct {expected_cash} (diff: {cash_diff})"
            )

        fee_diff = broker.total_fees - expected_fees
        if fee_diff != Decimal("0"):
            discrepancies.append(
                f"Fee ledger discrepancy: broker has {broker.total_fees}, fill logs reconstruct {expected_fees} (diff: {fee_diff})"
            )

        # 4. Verify NAV and P&L Identity (NAV - initial_cash == realized_pnl + unrealized_pnl - total_fees)
        nav_diff = Decimal("0")
        if current_prices is not None:
            unrealized_pnl = Decimal("0")
            for inst, qty in broker.positions.items():
                if qty > 0:
                    px = current_prices.get(inst)
                    if px is None:
                        discrepancies.append(
                            f"Missing current price mark for held position in {inst}"
                        )
                    else:
                        basis = broker.cost_basis.get(inst, Decimal("0"))
                        unrealized_pnl += (Decimal(str(qty)) * px) - basis

            nav = broker.get_nav(current_prices)
            expected_pnl = broker.realized_pnl + unrealized_pnl - broker.total_fees
            actual_pnl = nav - broker.initial_cash
            nav_diff = abs(actual_pnl - expected_pnl)
            if nav_diff > Decimal("1e-10"):
                discrepancies.append(
                    f"P&L and NAV identity discrepancy: NAV - initial ({actual_pnl}) != "
                    f"realized + unrealized - fees ({expected_pnl}) (diff: {nav_diff})"
                )

        is_reconciled = len(discrepancies) == 0

        return ReconciliationReport(
            is_reconciled=is_reconciled,
            discrepancy_count=len(discrepancies),
            discrepancies=tuple(discrepancies),
            total_orders_verified=total_orders,
            total_fills_verified=total_fills,
            cash_discrepancy=cash_diff,
            fee_discrepancy=fee_diff,
            position_discrepancies=position_discrepancies,
            nav_discrepancy=nav_diff,
        )
