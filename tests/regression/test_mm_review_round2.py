"""Independent round-two engine blockers: causal clocks and funded execution."""

from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from quantum.execution.models import Side
from quantum.research.microstructure.models import (
    AggressorSide,
    Level2Snapshot,
    PriceLevel,
    TradeEvent,
)
from quantum.risk.engine import RiskLimits
from quantum.strategies.market_making.execution_simulator import MarketMakingSimulator
from quantum.strategies.market_making.models import MMConfig
from quantum.strategies.market_making.scenarios import SyntheticTape

D = Decimal
START = datetime(2024, 1, 2, 9, 15, tzinfo=ZoneInfo("Asia/Kolkata"))


def snapshot(ms=0, sequence=1, mid=100, received=None, size=20):
    return Level2Snapshot(
        instrument="NSE:SYNTH_MM",
        exchange_timestamp=START + timedelta(milliseconds=ms),
        receive_timestamp=START + timedelta(milliseconds=ms if received is None else received),
        sequence_number=sequence,
        bids=[PriceLevel(price=float(D(str(mid)) - D("0.05")), size=size)],
        asks=[PriceLevel(price=float(D(str(mid)) + D("0.05")), size=size)],
    )


def trade(ms, sequence, *, received=None, side=AggressorSide.UNKNOWN, price=99.95, size=1):
    return TradeEvent(
        instrument="NSE:SYNTH_MM",
        exchange_timestamp=START + timedelta(milliseconds=ms),
        receive_timestamp=START + timedelta(milliseconds=ms if received is None else received),
        sequence_number=sequence,
        price=price,
        size=size,
        aggressor_side=side,
    )


def config(**kwargs):
    return MMConfig(
        **{
            "initial_inventory": 0,
            "target_inventory": 0,
            "hedging": False,
            "submission_ms": 1,
            "processing_ms": 0,
            "refresh_ms": 1000,
            **kwargs,
        }
    )


def run(events, cfg=None, limits=None):
    return MarketMakingSimulator(cfg or config(), limits).run(SyntheticTape(events, "round2", 42))


def test_mm_submission_is_invariant_to_undelivered_exchange_prices():
    results = [
        run(
            (
                snapshot(received=100),
                snapshot(50, 2, mid=hidden, received=500),
                trade(200, 3, received=500),
            ),
            config(submission_ms=500),
        )
        for hidden in (100, 1000)
    ]
    assert results[0]["quotes"] == results[1]["quotes"]
    assert results[0]["order_events"] == results[1]["order_events"]
    assert results[0]["order_events"][0]["status"] == "SUBMITTED"


def test_mm_submission_freshness_uses_received_exchange_timestamp():
    result = run(
        (snapshot(received=100), snapshot(90, 2, received=500), trade(200, 3, received=500)),
        config(submission_ms=500),
        RiskLimits(max_data_age_seconds=0.05),
    )
    assert result["order_events"][0]["reason"] == "STALE_DATA"


def test_mm_decision_does_not_gate_on_unseen_book_usability():
    sim = MarketMakingSimulator(config())
    sim.now = START
    snap = snapshot()
    sim._observed = (snap.bids, snap.asks)
    sim._observed_at = START
    sim._decision()
    assert sim._events[0]["status"] == "SUBMITTED"
    assert sim._tickets["q1"].reference == D(100)


def test_mm_fill_records_account_without_inventing_mid_observations():
    sim = MarketMakingSimulator(
        config(
            initial_inventory=10,
            hedging=True,
            hedge_threshold=1,
            hedge_ms=25,
            operational_cost_per_fill=D("1"),
        )
    )
    result = sim.run(
        tape := SyntheticTape((snapshot(), trade(200, 2, received=500)), "valuation", 42)
    )
    fill = result["fills"][0]
    assert fill["kind"] == "HEDGE"
    assert START + timedelta(milliseconds=25) not in [t for t, _ in sim._mids]
    assert any(
        p["inventory"] == 10 and p["timestamp"] == START.isoformat() for p in result["curve"]
    )
    assert any(p["timestamp"] == fill["timestamp"] and p["inventory"] == 5 for p in result["curve"])
    assert result["curve"][-1]["timestamp"] == tape.events[-1].exchange_timestamp.isoformat()
    assert D(result["curve"][-1]["equity"]) == sim.account.nav(
        {sim.config.instrument: sim._last_mid}
    )


def test_mm_final_mark_exports_age_and_staleness_without_refreshing_it_at_fill():
    result = run(
        (snapshot(), trade(200, 2, received=500)),
        config(
            initial_inventory=10, hedging=True, hedge_threshold=1, hedge_ms=25, max_data_age_ms=100
        ),
    )
    fill_point = next(
        p for p in result["curve"] if p["timestamp"] == result["fills"][0]["timestamp"]
    )
    assert fill_point["mark_timestamp"] == START.isoformat()
    assert fill_point["mark_age_ms"] == 25
    assert fill_point["mark_usable"] is True
    assert fill_point["mark_stale"] is False
    # An UNKNOWN tape event is still a real market observation at 200ms.
    assert result["risk"]["mark_timestamp"] == (START + timedelta(milliseconds=200)).isoformat()
    assert result["risk"]["mark_age_ms"] == 0


def test_mm_one_sided_final_book_keeps_last_usable_mark_timestamp():
    from quantum.research.microstructure.models import BookAction, BookUpdate
    from quantum.research.microstructure.models import Side as BookSide

    clear = BookUpdate(
        instrument="NSE:SYNTH_MM",
        exchange_timestamp=START + timedelta(milliseconds=200),
        receive_timestamp=START + timedelta(milliseconds=200),
        sequence_number=2,
        action=BookAction.CLEAR,
        side=BookSide.BID,
        price=99.95,
        size=0,
    )
    result = run((snapshot(), clear), config(max_data_age_ms=100))
    for point in (result["curve"][-1], result["risk"]):
        assert point["mark_timestamp"] == START.isoformat()
        assert point["mark_age_ms"] == 200
        assert point["mark_stale"] is True
        assert point["mark_usable"] is False


def funded_sim(**kwargs):
    sim = MarketMakingSimulator(
        config(**kwargs),
        RiskLimits(max_position_weight=1, max_gross_exposure=1, max_net_exposure=1),
    )
    sim.now = START
    sim._name = "funding"
    snap = snapshot()
    sim.book.apply_snapshot(snap)
    sim._mark()
    sim._observed = (snap.bids, snap.asks)
    sim._observed_at = START
    return sim


def test_mm_submission_reserves_fixed_fee_for_each_possible_unit_fill():
    sim = funded_sim(initial_cash=D("201"), operational_cost_per_fill=D("1"), maker_bps=0)
    sim._submit(Side.BUY, D("99.95"), 2)
    assert sim._events[-1]["reason"] == "CASH"
    assert not sim._active()


def test_mm_fragmented_fills_keep_their_own_remainder_funded():
    sim = funded_sim(initial_cash=D("202"), operational_cost_per_fill=D("1"), maker_bps=0)
    sim._submit(Side.BUY, D("99.95"), 2)
    ticket = sim._tickets["q1"]
    assert ticket.status == "SUBMITTED"
    # A changed execution price would afford this fragment alone but strand the
    # still-live second unit. Own remainder must not disappear from risk checks.
    assert sim._fill(ticket, 1, D("101.10")) == 0
    assert sim.account.cash == D(202)
    assert not sim._fills


def test_mm_one_unit_fragments_pay_all_fixed_fees_with_funded_remainder():
    sim = funded_sim(initial_cash=D("202"), operational_cost_per_fill=D("1"), maker_bps=0)
    sim._submit(Side.BUY, D("99.95"), 2)
    ticket = sim._tickets["q1"]
    assert sim._fill(ticket, 1, D("99.95")) == 1
    assert sim.account.cash >= ticket.remaining * D("100.95")
    assert sim._fill(ticket, 1, D("99.95")) == 1
    assert sim.account.cash == D("0.10")


def test_mm_sell_cannot_make_projected_nav_nonpositive():
    sim = funded_sim(initial_cash=D(200), operational_cost_per_fill=D(200), maker_bps=0)
    sim.account.apply_fill("bootstrap", sim.config.instrument, Side.BUY, 1, D(100))
    sim._submit(Side.SELL, D(100), 1)
    ticket = sim._tickets["q1"]
    assert sim._check(ticket, 1, D(100)) == "INVALID_STATE"


def test_mm_stale_deadline_cancels_without_waiting_for_another_feed():
    sim = MarketMakingSimulator(config(max_data_age_ms=50, cancellation_ms=20))
    result = sim.run(SyntheticTape((snapshot(), trade(100, 2, received=500)), "stale", 42))
    cancellations = [e for e in result["order_events"] if e["reason"] == "CANCEL_ACK"]
    assert (
        cancellations
        and cancellations[0]["timestamp"] == (START + timedelta(milliseconds=70)).isoformat()
    )
    assert not sim._active()


def test_mm_newer_delivery_invalidates_old_freshness_deadline():
    result = run(
        (snapshot(), snapshot(40, 2), trade(120, 3, received=500)),
        config(max_data_age_ms=50, cancellation_ms=20),
    )
    cancellations = [e for e in result["order_events"] if e["reason"] == "CANCEL_ACK"]
    assert (
        cancellations
        and cancellations[0]["timestamp"] == (START + timedelta(milliseconds=110)).isoformat()
    )


def test_mm_stale_cancel_keeps_reserved_exposure_until_arrival_and_allows_race():
    snap = snapshot().model_copy(
        update={"bids": [PriceLevel(price=99.95, size=20), PriceLevel(price=99.90, size=20)]}
    )
    result = run(
        (
            snap,
            trade(60, 2, received=500, side=AggressorSide.SELL, size=25),
            trade(100, 3, received=500),
        ),
        config(max_data_age_ms=50, cancellation_ms=20),
    )
    assert result["fills"] and result["fills"][0]["quantity"] == 5
    cancellations = [e for e in result["order_events"] if e["reason"] == "CANCEL_ACK"]
    assert cancellations and cancellations[0]["remaining"] == 5
    assert cancellations[0]["timestamp"] == (START + timedelta(milliseconds=70)).isoformat()


def test_mm_delayed_hedges_consume_each_displayed_unit_only_once():
    sim = funded_sim(initial_inventory=0, hedging=True, hedge_threshold=1, hedge_slippage_bps=0)
    sim.account.apply_fill("inventory", sim.config.instrument, Side.BUY, 10, D(100))
    # Two delayed orders share the same two units of displayed capacity. The
    # second cannot refill from a cached copy of the first order's depth.
    snap = snapshot(size=2)
    sim.book.apply_snapshot(snap)
    sim._submit(Side.SELL, D("99.95"), 2, "HEDGE")
    sim._submit(Side.SELL, D("99.95"), 2, "HEDGE")
    sim.now = START + timedelta(milliseconds=20)
    sim._arrival(sim._tickets["q1"])
    assert sim.book.best_bid is None
    sim._arrival(sim._tickets["q2"])
    assert sum(f["quantity"] for f in sim._fills) == 2
    assert sim._tickets["q2"].remaining == 2
    assert sim.book.last_sequence_number == 1
    assert sim.book.last_update_time == START


def test_mm_hedge_depth_depletion_preserves_fractional_unfilled_capacity():
    sim = funded_sim(hedging=True, hedge_slippage_bps=0)
    sim.account.apply_fill("inventory", sim.config.instrument, Side.BUY, 10, D(100))
    sim.book.apply_snapshot(snapshot(size=2.5))
    sim._submit(Side.SELL, D("99.95"), 4, "HEDGE")
    sim._arrival(sim._tickets["q1"])
    assert sim.book.best_bid.size == 0.5
    sim._submit(Side.SELL, D("99.95"), 1, "HEDGE")
    sim._arrival(sim._tickets["q2"])
    assert sum(f["quantity"] for f in sim._fills) == 2
    assert sim._tickets["q1"].status == "CANCELLED"
    assert sim._tickets["q2"].status == "CANCELLED"


def test_mm_post_only_rechecked_after_intervening_exchange_move():
    result = run(
        (snapshot(), snapshot(5, 2, mid=D("99.80")), trade(30, 3)), config(submission_ms=10)
    )
    events = [e for e in result["order_events"] if e["order_id"] == "q1"]
    assert events[0]["status"] == "SUBMITTED"
    assert events[1]["reason"] == "POST_ONLY_WOULD_CROSS"
    assert not result["fills"]


def test_mm_unknown_aggressor_cannot_fill_a_live_quote():
    result = run((snapshot(), trade(20, 2, size=100)))
    assert any(e["status"] == "ACKNOWLEDGED" for e in result["order_events"])
    assert not result["fills"]


def test_mm_stale_cancel_does_not_release_reservations_before_arrival():
    sim = MarketMakingSimulator(config(max_data_age_ms=50, cancellation_ms=20))
    sim.run(SyntheticTape((snapshot(), trade(65, 2, received=500)), "cancel-pending", 42))
    assert len(sim._active()) == 1
    assert sim._active()[0].cancel_pending
    assert sim._reservations()[0].remaining == 10


@pytest.mark.parametrize("side", [Side.BUY, Side.SELL])
def test_mm_own_remainder_exposure_survives_proposed_fragment(side):
    sim = funded_sim(initial_cash=D("1000"), maker_bps=0, operational_cost_per_fill=D(1))
    if side == Side.SELL:
        sim.account.apply_fill("inventory", sim.config.instrument, Side.BUY, 4, D(100))
    sim._submit(side, D(100), 2)
    ticket = sim._tickets["q1"]
    reservation = sim._reservations(ticket.quote.order_id, (ticket, 1))[0]
    assert reservation.remaining == 1
    assert reservation.fees == D(1)
    assert reservation.order.side == side
    assert sim._fill(ticket, 1, D(100)) == 1
    assert ticket.remaining == 1


def test_mm_stale_cancel_before_order_arrival_is_retried_after_activation():
    result = run(
        (snapshot(), trade(200, 2, received=500)),
        config(max_data_age_ms=50, cancellation_ms=20, submission_ms=100),
    )
    assert any(e["status"] == "CANCEL_REJECTED" for e in result["order_events"])
    assert any(e["reason"] == "CANCEL_ACK" for e in result["order_events"])
    assert result["risk"]["pending_orders"] == 0


def test_mm_later_hedge_uses_remaining_exchange_mid_not_cached_mark():
    sim = funded_sim(hedging=True, hedge_slippage_bps=0)
    sim.account.apply_fill("inventory", sim.config.instrument, Side.BUY, 10, D(100))
    snap = snapshot(size=2).model_copy(
        update={"bids": [PriceLevel(price=99.95, size=2), PriceLevel(price=99.85, size=10)]}
    )
    sim.book.apply_snapshot(snap)
    sim._submit(Side.SELL, D("99.95"), 2, "HEDGE")
    sim._submit(Side.SELL, D("99.95"), 2, "HEDGE")
    sim._arrival(sim._tickets["q1"])
    sim._arrival(sim._tickets["q2"])
    assert D(sim._fills[-1]["reference_mid"]) == D("99.95")
    assert len(sim._mids) == 1


def test_mm_sell_fragment_cannot_strand_fee_heavy_own_remainder():
    sim = funded_sim(initial_cash=D(302), maker_bps=0, operational_cost_per_fill=D(101))
    sim.account.apply_fill("inventory", sim.config.instrument, Side.BUY, 2, D(100))
    sim._submit(Side.SELL, D(100), 2)
    ticket = sim._tickets["q1"]
    assert ticket.status == "SUBMITTED"
    # A fee-heavy fragment leaves only 0.50 cash, insufficient for the live
    # remainder's 1.00 fee shortfall even after its own proceeds.
    sim.account.apply_fill("other-fee", sim.config.instrument, Side.BUY, 1, D(100), D("0.50"))
    assert sim._fill(ticket, 1, D(100)) == 0
