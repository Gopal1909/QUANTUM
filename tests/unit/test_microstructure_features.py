import pytest

from quantum.research.microstructure.models import (
    AggressorSide,
    PriceLevel,
    TradeEvent,
)


def test_quote_statistics_and_order_book_imbalance():
    from quantum.research.microstructure.features import (
        calculate_book_imbalance,
        calculate_quote_stats,
    )

    bids = [PriceLevel(price=100.0, size=200.0), PriceLevel(price=99.5, size=300.0)]
    asks = [PriceLevel(price=101.0, size=100.0), PriceLevel(price=101.5, size=200.0)]

    stats = calculate_quote_stats(bids, asks)
    assert stats["mid_price"] == 100.5
    assert stats["spread"] == 1.0
    assert stats["relative_spread"] == pytest.approx(1.0 / 100.5)
    assert stats["spread_bps"] == pytest.approx((1.0 / 100.5) * 10000.0)
    assert stats["best_bid_size"] == 200.0
    assert stats["best_ask_size"] == 100.0
    assert stats["total_bid_size"] == 500.0
    assert stats["total_ask_size"] == 300.0

    # Best-level imbalance: (200 - 100) / (200 + 100) = 100 / 300 = 1/3
    imb1 = calculate_book_imbalance(bids, asks, levels=1)
    assert imb1 == pytest.approx(1.0 / 3.0)

    # Multi-level imbalance: (500 - 300) / (500 + 300) = 200 / 800 = 0.25
    imb2 = calculate_book_imbalance(bids, asks, levels=2)
    assert imb2 == pytest.approx(0.25)


def test_microprice_calculations():
    from quantum.research.microstructure.features import calculate_microprice

    # Case 1: Symmetric depth -> microprice equals mid
    bids_sym = [PriceLevel(price=100.0, size=100.0)]
    asks_sym = [PriceLevel(price=101.0, size=100.0)]
    mp_sym = calculate_microprice(bids_sym, asks_sym)
    assert mp_sym["microprice"] == 100.5
    assert mp_sym["microprice_deviation"] == 0.0

    # Case 2: Bid size 300, ask size 100 -> heavy buyer demand -> microprice tilts towards ask (101.0)
    # Formula: (300 * 101.0 + 100 * 100.0) / (300 + 100) = (30300 + 10000) / 400 = 40300 / 400 = 100.75
    bids_heavy = [PriceLevel(price=100.0, size=300.0)]
    asks_heavy = [PriceLevel(price=101.0, size=100.0)]
    mp_heavy = calculate_microprice(bids_heavy, asks_heavy)
    assert mp_heavy["microprice"] == 100.75
    assert mp_heavy["microprice_deviation"] == pytest.approx(0.25)  # 100.75 - 100.5 = +0.25


def test_order_flow_imbalance_cont_kukanov_stoikov():
    from quantum.research.microstructure.features import calculate_ofi

    # Time t-1: Bid 100.0 @ 100, Ask 101.0 @ 100
    prev_bid = PriceLevel(price=100.0, size=100.0)
    prev_ask = PriceLevel(price=101.0, size=100.0)

    # Case A: Same prices, bid size increased from 100 to 150, ask size unchanged
    # Delta Bid = +50, Delta Ask = 0 -> OFI = +50
    curr_bid_a = PriceLevel(price=100.0, size=150.0)
    curr_ask_a = PriceLevel(price=101.0, size=100.0)
    ofi_a = calculate_ofi(curr_bid_a, curr_ask_a, prev_bid, prev_ask)
    assert ofi_a == 50.0

    # Case B: Bid price improved to 100.5 @ 80, Ask price unchanged
    # Delta Bid = +80 (new higher price), Delta Ask = 0 -> OFI = +80
    curr_bid_b = PriceLevel(price=100.5, size=80.0)
    curr_ask_b = PriceLevel(price=101.0, size=100.0)
    ofi_b = calculate_ofi(curr_bid_b, curr_ask_b, prev_bid, prev_ask)
    assert ofi_b == 80.0

    # Case C: Bid dropped to 99.5 @ 200 (liquidity disappeared at 100)
    # Delta Bid = -100 (old size wiped out), Delta Ask = 0 -> OFI = -100
    curr_bid_c = PriceLevel(price=99.5, size=200.0)
    curr_ask_c = PriceLevel(price=101.0, size=100.0)
    ofi_c = calculate_ofi(curr_bid_c, curr_ask_c, prev_bid, prev_ask)
    assert ofi_c == -100.0


def test_trade_flow_imbalance_and_classification():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from quantum.research.microstructure.features import (
        classify_trade_aggressor,
        compute_trade_flow_imbalance,
    )

    t = datetime(2024, 1, 1, 9, 15, tzinfo=ZoneInfo("Asia/Kolkata"))

    # 1. Classification via quote rule
    # Mid = 100.5. Trade at 101.0 is BUY. Trade at 100.0 is SELL.
    side1 = classify_trade_aggressor(
        trade_price=101.0,
        prev_trade_price=100.8,
        mid_price=100.5,
    )
    assert side1 == AggressorSide.BUY

    side2 = classify_trade_aggressor(
        trade_price=100.0,
        prev_trade_price=100.2,
        mid_price=100.5,
    )
    assert side2 == AggressorSide.SELL

    # Trade at mid: uses tick rule
    side3 = classify_trade_aggressor(
        trade_price=100.5,
        prev_trade_price=100.4,  # uptick
        mid_price=100.5,
    )
    assert side3 == AggressorSide.BUY

    # Indeterminate: no prev trade, trade at mid
    side4 = classify_trade_aggressor(
        trade_price=100.5,
        prev_trade_price=None,
        mid_price=100.5,
    )
    assert side4 == AggressorSide.UNKNOWN

    # 2. Compute aggregate trade flow imbalance
    trades = [
        TradeEvent(
            instrument="NSE:TEST",
            exchange_timestamp=t,
            receive_timestamp=t,
            price=101.0,
            size=100.0,
            aggressor_side=AggressorSide.BUY,
        ),
        TradeEvent(
            instrument="NSE:TEST",
            exchange_timestamp=t,
            receive_timestamp=t,
            price=100.0,
            size=40.0,
            aggressor_side=AggressorSide.SELL,
        ),
        TradeEvent(
            instrument="NSE:TEST",
            exchange_timestamp=t,
            receive_timestamp=t,
            price=100.5,
            size=10.0,
            aggressor_side=AggressorSide.UNKNOWN,
        ),
    ]
    tfi = compute_trade_flow_imbalance(trades)
    assert tfi["buy_volume"] == 100.0
    assert tfi["sell_volume"] == 40.0
    assert tfi["unknown_volume"] == 10.0
    assert tfi["net_aggressive_volume"] == 60.0  # 100 - 40
    assert tfi["volume_imbalance"] == pytest.approx((100.0 - 40.0) / (100.0 + 40.0))
