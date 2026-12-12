"""Single-use event-driven synthetic market maker; no external transport exists.

Two clocks: exchange events affect matching; receive events affect decisions.
At ties, external exchange events precede our arrivals: no retroactive fills.
"""

import heapq
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

import numpy as np

from quantum.execution.models import Order, OrderType, Side
from quantum.portfolio.accounting import Account
from quantum.research.microstructure.book import LimitOrderBook
from quantum.research.microstructure.features import calculate_ofi
from quantum.research.microstructure.markout import calculate_trade_markouts
from quantum.research.microstructure.models import (
    AggressorSide,
    BookAction,
    BookUpdate,
    Level2Snapshot,
    TradeEvent,
)
from quantum.risk.engine import Reservation, RiskGate, RiskLimits

from .input_validation import validate_tape
from .models import MakerFill, MMConfig, Quote
from .scenarios import SyntheticTape

D = Decimal


@dataclass
class Ticket:
    quote: Quote
    reference: Decimal | None
    remaining: int
    kind: str = "MAKER"
    status: str = "SUBMITTED"
    queue: object = None
    cancel_pending: bool = False
    cancel_requested: bool = False


class MarketMakingSimulator:
    def __init__(self, config: MMConfig, limits: RiskLimits | None = None):
        self.config = MMConfig.model_validate(config.model_dump())
        self.risk = RiskGate(limits or RiskLimits())
        self._exchange_risk = RiskGate(limits or RiskLimits())
        self.account = Account(self.config.initial_cash)
        self._used = False
        self._rng = np.random.default_rng(self.config.seed)
        self._heap = []
        self._serial = 0
        self._tickets = {}
        self._quotes = []
        self._fills = []
        self._events = []
        self._curve = []
        self._mids = []
        self._spread_capture = D(0)
        self._holding = D(0)
        self._hedge_pnl = D(0)
        self._slippage = D(0)
        self._turnover = D(0)
        self._last_mid = None
        self._last_mark_at = None
        self._observed = None
        self._observed_at = None
        self._observed_receive = None
        self._observation_version = 0
        self._last_refresh = None
        self._ofi = 0.0
        self._trade_imbalance = 0.0
        self._prev_bbo = None
        self._fill_scores = []
        self.book = LimitOrderBook(self.config.instrument)

    def kill(self, reason="KILL_SWITCH"):
        self.risk.kill(reason)
        self._exchange_risk.kill(reason)
        self._cancel_all(reason)

    def _cancel_all(self, reason):
        for ticket in self._active():
            ticket.status = "CANCELLED"
            self._log(ticket, reason)

    def _push(self, t, priority, kind, payload):
        self._serial += 1
        heapq.heappush(self._heap, (t, priority, self._serial, kind, payload))

    def _delay(self, ms):
        return timedelta(
            milliseconds=ms
            + (self._rng.uniform(0, self.config.jitter_ms) if self.config.jitter_ms else 0)
        )

    def _active(self):
        return [
            t
            for t in self._tickets.values()
            if t.status in {"SUBMITTED", "ACKNOWLEDGED", "PARTIALLY_FILLED"} and t.remaining > 0
        ]

    def _log(self, ticket, reason=""):
        self._events.append(
            {
                "timestamp": self.now.isoformat(),
                "order_id": ticket.quote.order_id,
                "status": ticket.status,
                "remaining": ticket.remaining,
                "reason": reason,
            }
        )

    def _quantity(self):
        return self.account.quantities().get(self.config.instrument, 0)

    def _usable(self):
        return (
            self.book.is_valid
            and not self.book.is_crossed
            and not self.book.is_locked
            and self.book.best_bid is not None
            and self.book.best_ask is not None
        )

    def _order(self, ticket, quantity=None):
        q = ticket.quote
        return Order(
            order_id=q.order_id,
            strategy="market_making",
            instrument=self.config.instrument,
            side=q.side,
            quantity=quantity or ticket.remaining,
            submitted_at=q.created_at,
            order_type=OrderType.LIMIT,
            limit_price=float(q.price),
        )

    def _fees(self, quantity, price, kind):
        rate = self.config.taker_bps if kind == "HEDGE" else self.config.maker_bps
        return (D(quantity) * price * rate / D(10000)).quantize(
            D("0.00000001")
        ) + self.config.operational_cost_per_fill

    def _reserved_fees(self, quantity, price, kind):
        # Integer fills may fragment into one-share executions, each charging
        # the fixed fee (and rounding its variable fee independently).
        return quantity * self._fees(1, price, kind)

    def _reservations(self, exclude=None, residual=None):
        reservations = tuple(
            Reservation(
                self._order(t),
                t.remaining,
                t.quote.price,
                self._reserved_fees(t.remaining, t.quote.price, t.kind),
            )
            for t in self._active()
            if t.quote.order_id != exclude
        )
        if residual is not None:
            ticket, remaining = residual
            if remaining > 0:
                order = self._order(ticket, remaining).model_copy(
                    update={"order_id": ticket.quote.order_id + ":remainder"}
                )
                reservations += (
                    Reservation(
                        order,
                        remaining,
                        ticket.quote.price,
                        self._reserved_fees(remaining, ticket.quote.price, ticket.kind),
                    ),
                )
        return reservations

    def _received_mid(self):
        if self._observed is None:
            return None
        bids, asks = self._observed
        return (D(str(bids[0].price)) + D(str(asks[0].price))) / 2

    def _check(self, ticket, quantity, price, *, phase="execution"):
        if phase != "submission":
            self._revalue()
        mid = self._received_mid() if phase == "submission" else self._last_mid
        market_at = self._observed_at if phase == "submission" else self.book.last_update_time
        if mid is None or market_at is None or (phase != "submission" and not self._usable()):
            return "INVALID_BOOK"
        pending = [t for t in self._active() if t is not ticket]
        q = self._quantity()
        buys = sum(t.remaining for t in pending if t.quote.side == Side.BUY)
        sells = sum(t.remaining for t in pending if t.quote.side == Side.SELL)
        if ticket.quote.side == Side.BUY and q + buys + quantity > self.config.inventory_limit:
            return "INVENTORY_LIMIT"
        if ticket.quote.side == Side.SELL and quantity + sells > q:
            return "POSITION"
        reservations = self._reservations(
            ticket.quote.order_id,
            (ticket, ticket.remaining - quantity) if phase == "fill" else None,
        )
        fees = (self._fees if phase == "fill" else self._reserved_fees)(
            quantity, price, ticket.kind
        )
        equity = self.account.nav({self.config.instrument: mid})
        sign = 1 if ticket.quote.side == Side.BUY else -1
        pending_cost = sum(
            (
                D(str(r.fees))
                + max(
                    D(0),
                    (1 if r.order.side == Side.BUY else -1) * r.remaining * (D(str(r.price)) - mid),
                )
                for r in reservations
            ),
            D(0),
        )
        projected_nav = equity - fees - sign * quantity * (price - mid) - pending_cost
        if projected_nav <= 0:
            return "INVALID_STATE"
        if ticket.quote.side == Side.SELL:
            buy_cash = sum(
                (
                    r.remaining * D(str(r.price)) + D(str(r.fees))
                    for r in reservations
                    if r.order.side == Side.BUY
                ),
                D(0),
            )
            sell_fee_shortfall = sum(
                (
                    max(D(0), D(str(r.fees)) - r.remaining * D(str(r.price)))
                    for r in reservations
                    if r.order.side == Side.SELL
                ),
                D(0),
            )
            if self.account.cash + quantity * price - fees < buy_cash + sell_fee_shortfall:
                return "CASH"
        gate = self.risk if phase == "submission" else self._exchange_risk
        reason = gate.check(
            self._order(ticket, quantity),
            price=price,
            fees=fees,
            now=self.now,
            last_market_at=market_at,
            reference_price=ticket.reference,
            cash=self.account.cash,
            equity=equity,
            positions=self.account.quantities(),
            marks={self.config.instrument: mid},
            pending=reservations,
        )
        if reason or ticket.quote.side != Side.SELL:
            return reason
        # Core RiskGate allows funded sales early. A fee-heavy reduction can
        # still increase remaining exposure as a fraction of post-cost NAV.
        # Do not count pending sales as reductions; reserve their downside and
        # all pending buys (including a proposed fill's live remainder).
        exposure = (q - quantity) * mid + sum(
            (
                r.remaining * max(D(str(r.price)), mid)
                for r in reservations
                if r.order.side == Side.BUY
            ),
            D(0),
        )
        weight = exposure / projected_nav
        for limit, rejection in (
            (gate.limits.max_position_weight, "POSITION_EXPOSURE"),
            (gate.limits.max_gross_exposure, "GROSS_EXPOSURE"),
            (gate.limits.max_net_exposure, "NET_EXPOSURE"),
        ):
            if weight > D(str(limit)):
                return rejection
        return None

    def _revalue(self):
        """Use current exchange depth for valuation, without observing new data."""
        if self._usable():
            bid, ask = self.book.best_bid, self.book.best_ask
            assert bid is not None and ask is not None
            mid = (D(str(bid.price)) + D(str(ask.price))) / 2
            if self._last_mid is not None:
                self._holding += self._quantity() * (mid - self._last_mid)
            self._last_mid = mid

    def _mark(self):
        self._revalue()
        if self._usable():
            assert self._last_mid is not None
            self._last_mark_at = self.book.last_update_time
            self._mids.append((self._last_mark_at, float(self._last_mid)))
        self._record()

    def _mark_status(self):
        assert self._last_mark_at is not None
        age = (self.now - self._last_mark_at).total_seconds() * 1000
        return {
            "mark_timestamp": self._last_mark_at.isoformat(),
            "mark_age_ms": age,
            "mark_usable": self._usable(),
            "mark_stale": age > self.config.max_data_age_ms,
        }

    def _record(self):
        """Value account state without manufacturing a market observation."""
        if self._last_mid is not None:
            nav = self.account.nav({self.config.instrument: self._last_mid})
            # Exchange protection must not disclose unseen marks by cancelling
            # strategy tickets or halting the received-information circuit.
            self._exchange_risk.observe(nav, self.now)
            self._curve.append(
                {
                    "timestamp": self.now.isoformat(),
                    "equity": str(nav),
                    "inventory": self._quantity(),
                    "cash": str(self.account.cash),
                    "mid": str(self._last_mid),
                    "inventory_utilization": self._quantity() / self.config.inventory_limit,
                    **self._mark_status(),
                }
            )

    def _submit(self, side, price, quantity, kind="MAKER"):
        if quantity <= 0:
            return
        quote = Quote(
            order_id=f"q{len(self._tickets) + 1}",
            side=side,
            price=price,
            quantity=quantity,
            created_at=self.now,
        )
        ticket = Ticket(quote, self._received_mid(), quantity, kind)
        reason = self._check(ticket, quantity, price, phase="submission")
        self._tickets[quote.order_id] = ticket
        self._quotes.append(quote.model_dump(mode="json") | {"kind": kind})
        if reason:
            ticket.status = "REJECTED"
            self._log(ticket, reason)
            return
        self._log(ticket)
        c = self.config
        latency = (
            c.hedge_ms
            if kind == "HEDGE"
            else c.signal_ms + c.decision_ms + c.submission_ms + c.processing_ms
        )
        self._push(self.now + self._delay(latency), 1, "arrival", ticket)
        # Explicit good-till deadline; expiry is not deferred until another trade.
        self._push(self.now + timedelta(milliseconds=c.quote_ttl_ms), 1, "expiry", ticket)

    def _fill(self, ticket, quantity, price):
        reason = self._check(ticket, quantity, price, phase="fill")
        if reason:
            ticket.status = "REJECTED"
            self._log(ticket, reason)
            return 0
        before = self._quantity()
        sign = 1 if ticket.quote.side == Side.BUY else -1
        fid = f"f{len(self._fills) + 1}"
        fees = self._fees(quantity, price, ticket.kind)
        self.account.apply_fill(
            fid, self.config.instrument, ticket.quote.side, quantity, price, fees
        )
        delta = sign * quantity * (self._last_mid - price)
        if ticket.kind == "MAKER":
            self._spread_capture += delta
        else:
            self._hedge_pnl += delta
        self._turnover += price * quantity
        fill = MakerFill(
            fill_id=fid,
            order_id=ticket.quote.order_id,
            side=ticket.quote.side,
            price=price,
            quantity=quantity,
            timestamp=self.now,
            reference_mid=self._last_mid,
            fair_before=self._fair(),
            inventory_before=before,
            inventory_after=self._quantity(),
            quote_age_seconds=(self.now - ticket.quote.created_at).total_seconds(),
            regime=self._name,
            kind=ticket.kind,
        )
        self._fills.append(fill.model_dump(mode="json") | {"fees": str(fees)})
        ticket.remaining -= quantity
        ticket.status = "FILLED" if ticket.remaining == 0 else "PARTIALLY_FILLED"
        self._log(ticket)
        # Own fills are immediately known, but unseen exchange marks are not.
        self._observe_received_risk()
        self._record()
        return quantity

    def _observe_received_risk(self):
        mid = self._received_mid()
        if mid is not None:
            self.risk.observe(self.account.nav({self.config.instrument: mid}), self.now)
            if self.risk.halted:
                self._cancel_all("RISK_CIRCUIT")

    def _fair(self):
        from .fair_value import estimate_fair_value

        if self._observed is None:
            return self._last_mid
        bids, asks = self._observed
        model = (
            "microprice"
            if self.config.policy == "microprice"
            else "ofi"
            if self.config.policy == "ofi"
            else "mid"
        )
        return estimate_fair_value(
            bids,
            asks,
            model=model,
            ofi=self._ofi,
            trade_imbalance=self._trade_imbalance,
            coefficient=self.config.feature_coefficient,
        )

    def _cancel(self, ticket):
        ticket.cancel_requested = True
        if not ticket.cancel_pending:
            ticket.cancel_pending = True
            self._push(self.now + self._delay(self.config.cancellation_ms), 1, "cancel", ticket)

    def _decision(self):
        from .quoting import quote_prices

        c = self.config
        if self.risk.halted or self._observed is None or self._observed_at is None:
            return
        if (self.now - self._observed_at).total_seconds() * 1000 > c.max_data_age_ms:
            for t in self._active():
                self._cancel(t)
            return
        if (
            self._last_refresh is not None
            and (self.now - self._last_refresh).total_seconds() * 1000 < c.refresh_ms
        ):
            return
        if self._active():
            for t in self._active():
                self._cancel(t)
            return
        self._last_refresh = self.now
        deviation = self._quantity() - c.target_inventory
        if c.hedging and abs(deviation) >= c.hedge_threshold:
            quantity = max(1, int(abs(deviation) * c.hedge_fraction))
            side = Side.SELL if deviation > 0 else Side.BUY
            observed_bids, observed_asks = self._observed
            px = D(str(observed_bids[0].price if side == Side.SELL else observed_asks[0].price))
            slip = c.hedge_slippage_bps / D(10000)
            px *= 1 - slip if side == Side.SELL else 1 + slip
            self._submit(side, px, quantity, "HEDGE")
            return
        try:
            bid, ask = quote_prices(
                self._fair(),
                deviation,
                c.sigma,
                policy=c.policy,
                tick=c.tick,
                half_spread=c.half_spread,
                gamma=c.gamma,
                k=c.k,
                horizon=c.horizon_seconds,
                min_spread=c.min_spread,
            )
        except ValueError:
            return
        self._submit(Side.BUY, bid, min(c.quote_size, c.inventory_limit - self._quantity()))
        self._submit(Side.SELL, ask, min(c.quote_size, self._quantity()))

    def _arrival(self, ticket):
        from .queue_model import QueuePosition, queue_ahead

        if ticket.status != "SUBMITTED":
            return
        c = self.config
        if (self.now - ticket.quote.created_at).total_seconds() * 1000 > c.quote_ttl_ms:
            ticket.status = "REJECTED"
            self._log(ticket, "EXPIRED")
            return
        reason = self._check(ticket, ticket.remaining, ticket.quote.price)
        if not reason and ticket.kind == "MAKER":
            if (
                ticket.quote.side == Side.BUY
                and ticket.quote.price >= D(str(self.book.best_ask.price))
            ) or (
                ticket.quote.side == Side.SELL
                and ticket.quote.price <= D(str(self.book.best_bid.price))
            ):
                reason = "POST_ONLY_WOULD_CROSS"
        if reason:
            ticket.status = "REJECTED"
            self._log(ticket, reason)
            return
        ticket.status = "ACKNOWLEDGED"
        self._log(ticket)
        if ticket.cancel_requested and not ticket.cancel_pending:
            self._cancel(ticket)
        self._push(self.now + self._delay(c.acknowledgement_ms), 3, "ack", ticket)
        if ticket.kind == "HEDGE":
            bids, asks = self.book.get_depth(100000)
            levels = bids if ticket.quote.side == Side.SELL else asks
            for level in levels:
                quantity = min(ticket.remaining, int(level.size))
                if quantity <= 0:
                    continue
                side_sign = D(1) if ticket.quote.side == Side.BUY else D(-1)
                price = D(str(level.price)) * (1 + side_sign * c.hedge_slippage_bps / D(10000))
                done = self._fill(ticket, quantity, price)
                if done:
                    # Endogenous executions consume current capacity, not a new
                    # exogenous feed event: preserve channel sequence and time.
                    depth = self.book._asks if ticket.quote.side == Side.BUY else self.book._bids
                    remaining = depth[level.price] - done
                    if remaining > 0:
                        depth[level.price] = remaining
                    else:
                        del depth[level.price]
                    self.book._check_crossed_locked()
                    self._revalue()
                    self._record()
                self._slippage += D(done) * abs(price - D(str(level.price)))
                if not ticket.remaining or ticket.status == "REJECTED":
                    break
            if ticket.remaining:
                ticket.status = "CANCELLED"
                self._log(ticket, "HEDGE_IOC_UNFILLED")
        else:
            bids, asks = self.book.get_depth(100000)
            levels = bids if ticket.quote.side == Side.BUY else asks
            ahead = sum(
                level.size
                for level in levels
                if (
                    D(str(level.price)) >= ticket.quote.price
                    if ticket.quote.side == Side.BUY
                    else D(str(level.price)) <= ticket.quote.price
                )
            )
            ticket.queue = QueuePosition(queue_ahead(ahead, c.queue_scenario), ticket.remaining)

    def _trade(self, event):
        from .fill_probability import fill_probability

        for ticket in self._active():
            if ticket.status not in {"ACKNOWLEDGED", "PARTIALLY_FILLED"} or ticket.kind != "MAKER":
                continue
            buy = ticket.quote.side == Side.BUY
            eligible = (
                (
                    event.aggressor_side == AggressorSide.SELL
                    and D(str(event.price)) <= ticket.quote.price
                )
                if buy
                else (
                    event.aggressor_side == AggressorSide.BUY
                    and D(str(event.price)) >= ticket.quote.price
                )
            )
            if not eligible:
                continue
            if (
                self.now - ticket.quote.created_at
            ).total_seconds() * 1000 > self.config.quote_ttl_ms:
                ticket.status = "CANCELLED"
                self._log(ticket, "QUOTE_TTL")
                continue
            volume = event.size
            if D(str(event.price)) != ticket.quote.price:
                volume *= self.config.trade_through_fraction
            if self.config.fill_mode == "conditional":
                p = fill_probability(
                    abs(float(ticket.quote.price - self._last_mid)),
                    0.1,
                    arrival_rate=self.config.arrival_rate,
                    decay=self.config.k,
                    queue_ahead=ticket.queue.ahead,
                    size=ticket.remaining,
                )
                outcome = int(self._rng.random() < p)
                self._fill_scores.append({"prediction": p, "outcome": outcome})
                if not outcome:
                    continue
            quantity = ticket.queue.trade(volume)
            if quantity:
                self._fill(ticket, quantity, ticket.quote.price)

    def run(self, tape: SyntheticTape):
        if self._used:
            raise ValueError("Simulator is single-use")
        self._used = True
        events = validate_tape(tape, self.config)
        self._name = tape.name
        for e in events:
            self._push(e.exchange_timestamp, 0, "market", e)
        end = events[-1].exchange_timestamp
        initialized = False
        while self._heap and self._heap[0][0] <= end:
            self.now, _, _, kind, payload = heapq.heappop(self._heap)
            if kind == "market":
                e = payload
                if isinstance(e, Level2Snapshot):
                    # Reuse the existing aggregated book. Snapshot reset does not reset our queue priority.
                    old_bids, old_asks = self.book.get_depth(100000)
                    self.book.apply_snapshot(e)
                    for t in self._active():
                        if t.queue is not None and self.config.cancellation_ahead_fraction:
                            old = old_bids if t.quote.side == Side.BUY else old_asks
                            new = e.bids if t.quote.side == Side.BUY else e.asks
                            reduction = max(
                                0,
                                sum(
                                    level.size
                                    for level in old
                                    if D(str(level.price)) == t.quote.price
                                )
                                - sum(
                                    level.size
                                    for level in new
                                    if D(str(level.price)) == t.quote.price
                                ),
                            )
                            t.queue.cancel(reduction, self.config.cancellation_ahead_fraction)
                elif isinstance(e, TradeEvent):
                    if self._usable():
                        self._trade(e)
                    self.book.apply_trade(e, consume_liquidity=True)
                elif isinstance(e, BookUpdate):
                    if e.action not in {
                        BookAction.ADD,
                        BookAction.MODIFY,
                        BookAction.DELETE,
                        BookAction.CLEAR,
                    }:
                        raise ValueError("Unsupported depth update action")
                    self.book.apply_update(e)
                if not self._usable():
                    self._exchange_risk.kill("INVALID_BOOK")
                self._mark()
                if not initialized and self._last_mid is not None:
                    initialized = True
                    q = self.config.initial_inventory
                    if q:
                        quote = Quote(
                            order_id="initial",
                            side=Side.BUY,
                            price=self._last_mid,
                            quantity=q,
                            created_at=self.now,
                        )
                        t = Ticket(quote, self._last_mid, q, "INITIAL")
                        reason = self._check(t, q, self._last_mid)
                        if reason:
                            raise ValueError(f"Initial inventory risk: {reason}")
                        self.account.apply_fill(
                            "initial", self.config.instrument, Side.BUY, q, self._last_mid
                        )
                        self._record()
                depth = self.book.get_depth(100000) if self._usable() else None
                self._push(
                    e.receive_timestamp + self._delay(self.config.feed_ms), 2, "feed", (e, depth)
                )
            elif kind == "feed":
                e, depth = payload
                if depth is None:
                    self.risk.kill("INVALID_BOOK")
                    self._cancel_all("INVALID_BOOK")
                if depth is not None and (
                    self._observed_at is None or e.exchange_timestamp > self._observed_at
                ):
                    self._observed = depth
                    self._observed_at = e.exchange_timestamp
                    self._observed_receive = self.now
                    self._observation_version += 1
                    self._push(
                        max(
                            self.now,
                            e.exchange_timestamp
                            + timedelta(milliseconds=self.config.max_data_age_ms),
                        ),
                        3,
                        "freshness",
                        self._observation_version,
                    )
                    b, a = depth[0][0], depth[1][0]
                    if self._prev_bbo is not None:
                        self._ofi = calculate_ofi(b, a, *self._prev_bbo)
                    self._prev_bbo = b, a
                    if isinstance(e, TradeEvent):
                        self._trade_imbalance = (
                            1.0
                            if e.aggressor_side == AggressorSide.BUY
                            else -1.0
                            if e.aggressor_side == AggressorSide.SELL
                            else 0.0
                        )
                    self._observe_received_risk()
                    self._decision()
            elif kind == "freshness":
                if payload == self._observation_version:
                    for ticket in self._active():
                        self._cancel(ticket)
            elif kind == "arrival":
                self._arrival(payload)
            elif kind == "expiry":
                if payload in self._active():
                    payload.status = "CANCELLED"
                    self._log(payload, "EXPIRED")
            elif kind == "cancel":
                if payload.status == "SUBMITTED":
                    payload.cancel_pending = False
                    self._events.append(
                        {
                            "timestamp": self.now.isoformat(),
                            "order_id": payload.quote.order_id,
                            "status": "CANCEL_REJECTED",
                            "remaining": payload.remaining,
                            "reason": "NOT_YET_AT_EXCHANGE",
                        }
                    )
                elif payload in self._active():
                    payload.status = "CANCELLED"
                    self._log(payload, "CANCEL_ACK")
            elif kind == "ack":
                self._events.append(
                    {
                        "timestamp": self.now.isoformat(),
                        "order_id": payload.quote.order_id,
                        "status": "ACK_RECEIVED",
                        "remaining": payload.remaining,
                        "reason": "",
                    }
                )
        self.now = end
        self._record()
        return self._report(tape)

    def _report(self, tape):
        if self._last_mid is None:
            raise ValueError("No valid marks")
        marks = {self.config.instrument: self._last_mid}
        net = self.account.nav(marks) - self.account.initial_cash
        costs = self.account.total_fees
        realized = self.account.realized_pnl
        unrealized = self.account.unrealized_pnl(marks)
        residual = net - (self._spread_capture + self._holding + self._hedge_pnl - costs)
        if abs(residual) > D("0.00000001") or abs(net - (realized + unrealized - costs)) > D(
            "0.00000001"
        ):
            raise ArithmeticError("P&L reconciliation failed")
        markouts = []
        times = [t for t, _ in self._mids]
        mids = [m for _, m in self._mids]
        for f in self._fills:
            if f["kind"] != "MAKER":
                continue
            from datetime import datetime

            side = AggressorSide.SELL if f["side"] == "BUY" else AggressorSide.BUY
            m = calculate_trade_markouts(
                float(f["price"]),
                datetime.fromisoformat(f["timestamp"]),
                side,
                times,
                mids,
                horizons_seconds=[0.1, 1.0, 5.0],
                pre_trade_mid=float(f["reference_mid"]),
            )
            # Reject arbitrarily late observations instead of inventing horizon precision.
            for outcome in m["horizons"].values():
                if "actual_time" in outcome:
                    lag = (
                        datetime.fromisoformat(outcome["actual_time"])
                        - datetime.fromisoformat(outcome["target_time"])
                    ).total_seconds()
                    if lag > self.config.markout_max_lag_ms / 1000:
                        horizon = outcome["horizon_seconds"]
                        outcome.clear()
                        outcome.update(
                            horizon_seconds=horizon, status="HORIZON_OBSERVATION_TOO_LATE"
                        )
            markouts.append(
                {"fill_id": f["fill_id"], "quantity": f["quantity"], "outcomes_only": True, **m}
            )
        peak = self.account.initial_cash
        max_dd = D(0)
        for pt in self._curve:
            eq = D(pt["equity"])
            peak = max(peak, eq)
            dd = (peak - eq) / peak
            pt["drawdown"] = str(dd)
            max_dd = max(max_dd, dd)
        maker_fills = [f for f in self._fills if f["kind"] == "MAKER"]
        return {
            "result_class": "SYNTHETIC_SIMULATION",
            "synthetic": True,
            "dataset_version": tape.dataset_version,
            "scenario": tape.name,
            "policy": self.config.policy,
            "parameters": self.config.model_dump(mode="json"),
            "quotes": self._quotes,
            "fills": self._fills,
            "order_events": self._events,
            "curve": self._curve,
            "markouts": markouts,
            "fill_scores": self._fill_scores,
            "pnl": {
                "net_pnl": str(net),
                "gross_pnl": str(net + costs),
                "realized_pnl": str(realized),
                "unrealized_pnl": str(unrealized),
                "gross_spread_capture": str(self._spread_capture),
                "inventory_holding_pnl": str(self._holding),
                "hedge_execution_pnl": str(self._hedge_pnl),
                "total_costs": str(costs),
                "hedge_slippage": str(self._slippage),
                "slippage_is_already_in_hedge_pnl": True,
                "adverse_selection_is_diagnostic_not_additive": True,
                "reconciliation_residual": str(residual),
            },
            "metrics": {
                "return": str(net / self.account.initial_cash),
                "max_drawdown": str(max_dd),
                "turnover": str(self._turnover),
                "maker_fill_count": len(maker_fills),
                "fill_ratio": sum(f["quantity"] for f in maker_fills)
                / max(1, sum(q["quantity"] for q in self._quotes if q["kind"] == "MAKER")),
                "quote_count": len(self._quotes),
                "hedge_fill_count": sum(f["kind"] == "HEDGE" for f in self._fills),
            },
            "risk": {
                "live_execution": "UNAVAILABLE",
                "halted": self.risk.halted or self._exchange_risk.halted,
                "inventory": self._quantity(),
                "pending_orders": len(self._active()),
                "long_only": True,
                **self._mark_status(),
            },
            "limitations": [
                "Toy synthetic tape; no NSE calibration or real profitability evidence",
                "Aggregated depth cannot establish exact FIFO queue priority",
                "External tape is exogenous; simulated fills do not change future recorded events",
                "Same-instrument long-only inventory reduction, no shorting, cross-asset hedge or financing",
                "Fees are fictional bps, not verified Indian statutory charges; rebates unsupported",
                "Fixed configured absolute volatility, no claim of predictive OFI/microprice or calibrated probabilities",
                "End-of-data open inventory marked, not forcibly liquidated; pending messages not drained into invented market",
            ],
        }
