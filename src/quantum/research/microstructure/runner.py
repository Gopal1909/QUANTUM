"""Replay and feature analysis runner for market microstructure event streams."""

from typing import Any

import numpy as np

from .book import LimitOrderBook
from .execution_quality import calculate_execution_quality
from .features import (
    calculate_book_imbalance,
    calculate_microprice,
    calculate_ofi,
    calculate_quote_stats,
    compute_trade_flow_imbalance,
)
from .impact import calculate_kyle_lambda
from .markout import calculate_trade_markouts
from .models import (
    AggressorSide,
    BookUpdate,
    Level2Snapshot,
    TradeEvent,
)
from .volatility import (
    calculate_microstructure_noise,
    calculate_realized_volatility,
)


def analyze_microstructure_stream(
    events: list[Level2Snapshot | BookUpdate | TradeEvent],
    horizons_seconds: list[float] | None = None,
) -> dict[str, Any]:
    """Replay an event stream deterministically and extract comprehensive microstructure features."""
    if not events:
        raise ValueError("Events stream cannot be empty")

    if horizons_seconds is None:
        horizons_seconds = [0.1, 1.0, 5.0]

    instrument = events[0].instrument
    book = LimitOrderBook(instrument=instrument)

    time_series = []
    trade_records = []
    ofi_series = []

    prev_bbo = None

    for evt in events:
        if isinstance(evt, Level2Snapshot):
            book.apply_snapshot(evt)
        elif isinstance(evt, BookUpdate):
            book.apply_update(evt)
        elif isinstance(evt, TradeEvent):
            book.apply_trade(evt)
            trade_records.append(evt)

        if book.is_valid and book.best_bid is not None and book.best_ask is not None:
            dt = book.last_update_time
            bids, asks = book.get_depth(levels=5)
            stats = calculate_quote_stats(bids, asks)
            imb1 = calculate_book_imbalance(bids, asks, levels=1)
            imb5 = calculate_book_imbalance(bids, asks, levels=5)
            mp = calculate_microprice(bids, asks)

            curr_bbo = (book.best_bid, book.best_ask)
            if prev_bbo is not None:
                step_ofi = calculate_ofi(curr_bbo[0], curr_bbo[1], prev_bbo[0], prev_bbo[1])
                ofi_series.append(step_ofi)
            prev_bbo = curr_bbo

            time_series.append(
                {
                    "timestamp": dt,
                    "mid_price": stats["mid_price"],
                    "spread": stats["spread"],
                    "spread_bps": stats["spread_bps"],
                    "imbalance_l1": imb1,
                    "imbalance_l5": imb5,
                    "microprice": mp["microprice"],
                    "microprice_deviation": mp["microprice_deviation"],
                }
            )

    if not time_series:
        raise ValueError("No valid book states reconstructed from stream")

    # Mid-price arrays
    mids = np.array([pt["mid_price"] for pt in time_series], dtype=float)
    spreads = np.array([pt["spread"] for pt in time_series], dtype=float)
    spread_bps = np.array([pt["spread_bps"] for pt in time_series], dtype=float)
    imbalances = np.array([pt["imbalance_l1"] for pt in time_series], dtype=float)
    times = [pt["timestamp"] for pt in time_series]

    # Volatility and noise
    vol_res = calculate_realized_volatility(mids)
    noise_res = (
        calculate_microstructure_noise(mids)
        if len(mids) >= 4
        else {"autocorrelation_lag_1": 0.0, "interpretation": "Insufficient observations"}
    )

    # Trade flow
    trade_flow = compute_trade_flow_imbalance(trade_records)

    # Execution quality & markouts
    trade_markouts = []
    eff_spreads = []
    real_spreads = []

    signed_vols = []
    price_impacts = []

    for tr in trade_records:
        # Find prevailing mid at or right before trade
        prior_mids = [
            pt["mid_price"] for pt in time_series if pt["timestamp"] <= tr.exchange_timestamp
        ]
        pre_mid = prior_mids[-1] if prior_mids else mids[0]

        # Calculate markout across horizons
        mko = calculate_trade_markouts(
            fill_price=tr.price,
            trade_time=tr.exchange_timestamp,
            aggressor_side=tr.aggressor_side,
            future_times=times,
            future_mids=list(mids),
            horizons_seconds=horizons_seconds,
            pre_trade_mid=pre_mid,
        )
        trade_markouts.append(mko)

        # 1-second horizon post mid for execution quality
        h1 = mko["horizons"].get("1.0s", {})
        post_mid = h1.get("post_mid", pre_mid)

        eq = calculate_execution_quality(
            fill_price=tr.price,
            pre_trade_mid=pre_mid,
            post_trade_mid=post_mid,
            side=tr.aggressor_side,
        )
        eff_spreads.append(eq["effective_spread"])
        real_spreads.append(eq["realized_spread"])

        # Signed volume and price impact for Kyle's lambda
        s = (
            1.0
            if tr.aggressor_side == AggressorSide.BUY
            else -1.0
            if tr.aggressor_side == AggressorSide.SELL
            else 0.0
        )
        signed_vols.append(s * tr.size)
        price_impacts.append(post_mid - pre_mid)

    # Kyle's lambda
    if len(signed_vols) >= 2 and any(v != 0 for v in signed_vols):
        try:
            kyle_res = calculate_kyle_lambda(signed_vols, price_impacts)
        except ValueError:
            kyle_res = {"kyle_lambda": 0.0, "r_squared": 0.0}
    else:
        kyle_res = {"kyle_lambda": 0.0, "r_squared": 0.0}

    return {
        "result_class": "SYNTHETIC_MICROSTRUCTURE_RESEARCH",
        "instrument": instrument,
        "total_events": len(events),
        "valid_book_snapshots": len(time_series),
        "summary": {
            "average_spread": float(np.mean(spreads)),
            "average_spread_bps": float(np.mean(spread_bps)),
            "average_order_imbalance": float(np.mean(imbalances)),
            "total_ofi": float(sum(ofi_series)),
            "trade_flow": trade_flow,
            "realized_volatility": vol_res["realized_volatility"],
            "noise_autocorrelation": noise_res["autocorrelation_lag_1"],
            "kyle_lambda": kyle_res["kyle_lambda"],
            "kyle_r_squared": kyle_res["r_squared"],
            "trade_count": len(trade_records),
            "average_effective_spread": float(np.mean(eff_spreads)) if eff_spreads else 0.0,
            "average_realized_spread": float(np.mean(real_spreads)) if real_spreads else 0.0,
        },
        "markouts_sample": trade_markouts[:5],
        "limitation": (
            "Research analysis on synthetic order-book event stream; "
            "NOT real exchange market data or queue position proof."
        ),
    }
