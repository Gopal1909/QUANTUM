# Decimal simulation accounting

These modules have **no broker connection or live-order path**. Cost names resemble
Indian transaction-charge categories only to make assumptions explicit. They do not
encode, verify, or claim current or historical legal rates.

## Public API

```python
from quantum.execution.costs import CostSchedule
from quantum.portfolio import Account, Position

# Number = Decimal | int | float | str
CostSchedule.synthetic_example() -> CostSchedule
CostSchedule.charges(
    quantity: int, price: Decimal | float | str, side: Side | str,
    when: datetime,
) -> dict[str, Decimal]
Account(initial_cash: Number)
Account.apply_fill(
    fill_id: str, instrument: str, side: Side | str, quantity: int,
    price: Number, fees: Number = 0,
) -> bool
Account.quantities() -> dict[str, int]
Account.nav(marks: dict[str, Number]) -> Decimal
Account.unrealized_pnl(marks: dict[str, Number]) -> Decimal
Position(quantity: int, average_cost: Decimal)  # immutable snapshot
```

`Side` is `quantum.execution.models.Side`; string values are exactly `BUY` and
`SELL`. `charges` also accepts integer prices at runtime. Supply Decimal or decimal
strings for monetary intent; floats are converted with `Decimal(str(value))`, not
`Decimal(value)` and never participate directly in currency arithmetic.

## Explicit synthetic cost schedules

`CostSchedule` is a frozen Pydantic model with extra fields forbidden. Required
metadata are nonblank `version` and `source`, `effective_from` and `effective_to`
calendar dates, and a strict boolean `synthetic`. This simulation-only build rejects
`synthetic=False`; no real tax schedule is supplied.

Every component defaults to Decimal zero; these independent parameters are not
inferred from source names, dates, or supposed tax rules:

| Field | Simulation calculation |
| --- | --- |
| `brokerage_bps` | turnover times rate / 10,000, either side |
| `stt_buy_bps`, `stt_sell_bps` | turnover times selected side's rate / 10,000 |
| `exchange_bps` | turnover times rate / 10,000, either side |
| `sebi_bps` | turnover times rate / 10,000, either side |
| `stamp_buy_bps` | turnover times rate / 10,000 on buys; zero on sells |
| `other_bps` | turnover times rate / 10,000, either side |
| `gst_rate` | unit fraction of rounded brokerage + exchange + sebi |

Turnover is quantity times execution price. **The GST base is a deliberately
simplified example, not an authoritative tax rule.** Each component is rounded to
two decimal places using `ROUND_HALF_UP`; `total` is the sum of these rounded
components (including GST). The returned keys are `brokerage`, `stt`, `exchange`,
`sebi`, `stamp`, `gst`, `other`, `total`. Use `charges(...)["total"]` as the fill fee.
Rounding is per execution, so separately rounded partial fills may cost differently
from one combined fill.

All rates must be finite and nonnegative, with basis points at most 10,000 and GST
at most 1. Booleans are not rates. Quantity must be a positive strict integer and
price finite and positive. `when` must be an aware datetime; its **Asia/Kolkata**
calendar date must lie inside the inclusive effective interval. Naive datetimes and
out-of-interval fills are refused, not silently assigned another schedule.

`synthetic_example()` uses arbitrary fictional rates (bps: brokerage 7, buy STT 2,
sell STT 9, exchange 3, sebi 1, buy stamp 4, other 0.5; GST fraction 0.07), version
`synthetic-example-v1`, interval 2000-01-01 through 2099-12-31, and source
`SYNTHETIC_NOT_INDIAN_LEGAL_RATES`. None are verified legal charges.

## Fully funded long-only ledger

- `initial_cash`, `cash`, `realized_pnl`, and `total_fees` are read-only Decimal
  properties. `positions` returns a new dictionary of frozen Position values;
  `quantities()` also returns a detached snapshot. Private internals are not a
  security sandbox for untrusted Python code.
- Initial cash and fees must be finite and nonnegative. Execution price must be
  finite and positive; quantity is a positive strict integer. Booleans, NaN,
  infinity, malformed numbers, blank IDs/instruments, and unknown sides fail.
- A buy debits execution notional plus fees. A sell credits notional minus fees.
  Cash may not become negative and sells may not exceed existing holdings.
- Buy average cost is quantity-weighted acquisition price **excluding fees**.
  Partial sells retain that average. Gross realized P&L is sold quantity times
  (sale price minus average cost). Fees accumulate separately, including on buys.
- `apply_fill` validates and computes the complete transition before committing any
  cash, fees, positions, P&L, or ID. Refused fills do not consume IDs.
- A first successful ID returns `True`. Replaying that ID with the same validated
  instrument, side, quantity, Decimal price, and Decimal fees returns `False`, even
  after the holding is closed. Any changed payload raises `ValueError`. Numerically
  equivalent encodings such as `10`, `"10.0"`, and `Decimal("10")` are equivalent;
  identifiers themselves are preserved exactly. Give each partial fill its own ID.
- A full close removes the position. There is **no end-of-data liquidation**, date
  trigger, mark-induced trade, funding, margin, shorting, deposit, or withdrawal.

Both valuation methods require a finite nonnegative mark for every open holding.
Zero is accepted for a total-loss mark; missing, boolean, negative and nonfinite
marks are refused. Unheld extra marks are unused. Valuation never mutates holdings.

```text
NAV = cash + sum(quantity * mark)
unrealized P&L = sum(quantity * (mark - average_cost))
NAV - initial_cash = realized P&L + unrealized P&L - total_fees
```

The tests assert the identity and exact cash for terminating-decimal examples.
Average costs are not rounded to cents; nonterminating weighted averages use the
active Python Decimal context (normally 28 significant digits), so comparisons for
such cases must allow context-level rounding. This is an in-memory, single-writer
ledger, not a durable transactional store or settlement/tax-lot accounting system.
External strategy/risk controllers remain responsible for pre-trade limits,
reservations, market/data checks and order lifecycle; this ledger still rechecks
cash and long-only holdings when each fill is applied.

## Verification

Run with the repository interpreter, without credentials or network access:

```bash
.venv/Scripts/python.exe -m pytest tests/unit/test_costs.py tests/unit/test_accounting.py -q
.venv/Scripts/python.exe -m pytest -q
```

Tests cover metadata/rate refusal, frozen configuration, half-up side-specific
components, simplified GST, Kolkata date boundaries, Decimal partial fills and
P&L, replay/conflict handling, atomic failed fills, cash/holding limits, fee
integration, read-only snapshots, and complete finite marks. They establish
simulation arithmetic behavior, not exchange execution accuracy or profitability.
