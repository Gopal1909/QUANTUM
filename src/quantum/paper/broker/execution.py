"""Execution simulation policies (crossing, latency, queue depth, slippage)."""

from datetime import timedelta
from decimal import Decimal

from quantum.execution.models import OrderType, Side
from quantum.paper.broker.orders import PaperOrder
from quantum.paper.feed.models import MarketEvent, QuoteEvent


def simulate_execution(
    paper_order: PaperOrder,
    event: MarketEvent,
    latency: timedelta,
    slippage_bps: Decimal = Decimal("0"),
    max_participation: float = 1.0,
) -> tuple[int, Decimal, Decimal] | None:
    """Evaluate whether an order fills against an incoming market quote.

    Returns:
        (fill_quantity, fill_price, slippage) or None if order cannot execute.
    """
    if not isinstance(event, QuoteEvent):
        return None

    if event.instrument != str(paper_order.order.instrument):
        return None

    # Latency check: quote must be received after submission + latency
    if event.received_ts < paper_order.submission_time + latency:
        return None

    order = paper_order.order
    remaining = paper_order.remaining_quantity
    if remaining <= 0:
        return None

    if order.order_type == OrderType.MARKET:
        if order.side == Side.BUY:
            ref_px = event.ask_price
            avail_qty = max(1, int(event.ask_size * max_participation))
            fill_qty = min(remaining, avail_qty)
            slippage = ref_px * slippage_bps / Decimal("10000")
            fill_px = ref_px + slippage
            return fill_qty, fill_px, slippage
        else:
            ref_px = event.bid_price
            avail_qty = max(1, int(event.bid_size * max_participation))
            fill_qty = min(remaining, avail_qty)
            slippage = ref_px * slippage_bps / Decimal("10000")
            fill_px = ref_px - slippage
            return fill_qty, fill_px, slippage

    elif order.order_type == OrderType.LIMIT:
        limit_px = Decimal(str(order.limit_price))
        if order.side == Side.BUY:
            # Buy limit fills if market ask <= limit price
            if event.ask_price <= limit_px:
                ref_px = event.ask_price
                avail_qty = max(1, int(event.ask_size * max_participation))
                fill_qty = min(remaining, avail_qty)
                slippage = ref_px * slippage_bps / Decimal("10000")
                fill_px = min(limit_px, ref_px + slippage)
                return fill_qty, fill_px, slippage
        else:
            # Sell limit fills if market bid >= limit price
            if event.bid_price >= limit_px:
                ref_px = event.bid_price
                avail_qty = max(1, int(event.bid_size * max_participation))
                fill_qty = min(remaining, avail_qty)
                slippage = ref_px * slippage_bps / Decimal("10000")
                fill_px = max(limit_px, ref_px - slippage)
                return fill_qty, fill_px, slippage

    elif order.order_type == OrderType.STOP:
        stop_px = Decimal(str(order.stop_price))
        if order.side == Side.BUY and event.ask_price >= stop_px:
            ref_px = event.ask_price
            fill_qty = min(remaining, max(1, int(event.ask_size * max_participation)))
            slippage = ref_px * slippage_bps / Decimal("10000")
            fill_px = ref_px + slippage
            return fill_qty, fill_px, slippage
        elif order.side == Side.SELL and event.bid_price <= stop_px:
            ref_px = event.bid_price
            fill_qty = min(remaining, max(1, int(event.bid_size * max_participation)))
            slippage = ref_px * slippage_bps / Decimal("10000")
            fill_px = ref_px - slippage
            return fill_qty, fill_px, slippage

    return None
