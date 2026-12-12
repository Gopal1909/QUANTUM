"""Synthetic long-PUT / funded-long-underlying theoretical hedge tracer.

Separate from Account and DerivativesLedger; not broker/RiskGate integration or
an execution security boundary. CALL hedges require shorts and are refused:
there is no borrow, short collateral, margin or financing model here. Rate is
pricing-only, cash earns no interest; nonzero dividends are refused. Premium is
an explicit SYNTHETIC_INPUT per unit, not a model or exchange fill. Option marks
are BSM_THEORETICAL (binary64 converted via str to Decimal).

ACT/365F maturity uses each received observation's own event timestamp. This is
a conservative discrete receive-clock model, not exchange arrival replay. One
pending whole-share target blocks replacement. Targets round half-even; no
liquidity/partial-fill model, spread, impact or tax schedule. No settlement or
end liquidation; end-of-data orders remain pending. Monetary arithmetic uses
96-digit half-even Decimal; weighted basis may round, not currency-quantized.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal

from quantum.research.options.greeks import analytic_greeks
from quantum.research.options.ledger import _accounting, _contract, _decimal, _text, _time
from quantum.research.options.models import OptionContract
from quantum.research.options.pricing import _number, bsm_price


@dataclass(frozen=True)
class SyntheticHedgeObservation:
    event_ts: datetime
    received_ts: datetime
    spot: Decimal
    annual_volatility: float
    source: str
    synthetic: bool

    def __post_init__(self):
        object.__setattr__(self, "event_ts", _time(self.event_ts))
        object.__setattr__(self, "received_ts", _time(self.received_ts))
        _decimal(self.spot, "spot")
        _text(self.source, "source")
        if _number(self.annual_volatility, "annual_volatility") <= 0:
            raise ValueError("annual_volatility must be positive")
        if self.synthetic is not True:
            raise ValueError("explicit synthetic=True required")
        if self.spot <= 0 or self.received_ts < self.event_ts:
            raise ValueError("positive spot and receive >= event required")


@dataclass(frozen=True)
class HedgeDecision:
    decision_ts: datetime
    reference_event_ts: datetime
    reference_spot: Decimal
    option_delta: Decimal
    target: int


@dataclass(frozen=True)
class SyntheticHedgeFill:
    decision_ts: datetime
    event_ts: datetime
    fill_ts: datetime
    quantity: int
    price: Decimal
    fee: Decimal
    cash: Decimal
    underlying_quantity: int
    evidence_class: str = "SYNTHETIC_HEDGE_FILL"


@dataclass(frozen=True)
class HedgeRejection:
    timestamp: datetime
    decision_ts: datetime
    target: int
    reason: str


@dataclass(frozen=True)
class HedgeSnapshot:
    event_ts: datetime
    received_ts: datetime
    spot: Decimal
    option_mark: Decimal
    option_delta: Decimal
    underlying_quantity: int
    net_delta: Decimal
    cash: Decimal
    nav: Decimal
    realized_gross: Decimal
    unrealized_gross: Decimal
    total_fees: Decimal


@dataclass(frozen=True)
class HedgeReport:
    initial_cash: Decimal
    cash: Decimal
    option_quantity: int
    underlying_quantity: int
    option_mark: Decimal
    nav: Decimal
    realized_gross: Decimal
    unrealized_gross: Decimal
    gross_pnl: Decimal
    total_fees: Decimal
    decisions: tuple[HedgeDecision, ...]
    fills: tuple[SyntheticHedgeFill, ...]
    pending_target: int | None
    rejections: tuple[HedgeRejection, ...]
    snapshots: tuple[HedgeSnapshot, ...]
    halted: bool
    halt_ts: datetime | None
    initial_premium_evidence: str = "SYNTHETIC_INPUT"
    option_mark_evidence: str = "BSM_THEORETICAL"
    evidence_class: str = "SYNTHETIC_SIMULATION"


@_accounting
def run_delta_hedge(
    contract: OptionContract,
    observations,
    *,
    initial_cash: Decimal,
    option_quantity: int,
    initial_premium: Decimal,
    rate: float,
    dividend: float,
    execution_delay_seconds: float,
    fee_bps: Decimal,
    underlying_limit: int,
    max_loss: Decimal | None = None,
) -> HedgeReport:
    if max_loss is not None:
        _decimal(max_loss, "max_loss")
    contract = _contract(contract)
    if contract.option_type != "PUT":
        raise ValueError("CALL hedge requires short underlying; unsupported")
    if contract.exercise_style != "EUROPEAN" or contract.settlement != "CASH":
        raise ValueError("only EUROPEAN CASH contracts supported")
    if type(option_quantity) is not int or not 0 < option_quantity <= 1000000:
        raise ValueError("option_quantity must be integer in [1, 1000000]")
    if option_quantity % contract.lot_size:
        raise ValueError("option_quantity violates lot size")
    if type(underlying_limit) is not int or not 0 <= underlying_limit <= 1000000:
        raise ValueError("underlying_limit must be integer in [0, 1000000]")
    for name, value in (
        ("initial_cash", initial_cash),
        ("initial_premium", initial_premium),
        ("fee_bps", fee_bps),
    ):
        _decimal(value, name)
    rate = _number(rate, "rate")
    if _number(dividend, "dividend") != 0:
        raise ValueError("nonzero dividend accounting unsupported")
    delay_seconds = _number(execution_delay_seconds, "execution delay", nonnegative=True)
    if delay_seconds > 31536000:
        raise ValueError("execution delay exceeds one year")
    if Decimal(str(delay_seconds)) * 1000000 % 1:
        raise ValueError("execution delay requires microsecond precision")
    collected = []
    for count, item in enumerate(observations, 1):
        if count > 100000:
            raise ValueError("require 1..100000 observations")
        collected.append(item)
    if not collected:
        raise ValueError("require 1..100000 observations")
    observations = tuple(collected)
    previous = None
    for observation in observations:
        if not isinstance(observation, SyntheticHedgeObservation):
            raise ValueError("requires SyntheticHedgeObservation")
        observation.__post_init__()
        if observation.received_ts >= contract.expiry:
            raise ValueError("observations must be received pre-expiry; no settlement")
        if previous is not None and (
            observation.event_ts <= previous.event_ts
            or observation.received_ts <= previous.received_ts
        ):
            raise ValueError("event and receive clocks must both strictly increase")
        previous = observation
    units = contract.multiplier * option_quantity
    cash = initial_cash - initial_premium * units
    if cash < 0:
        raise ValueError("insufficient initial premium funding")
    quantity = 0
    basis = realized = fees = Decimal(0)
    pending = None
    decisions, fills, rejections, snapshots = [], [], [], []
    halt_ts = None
    delay = timedelta(seconds=execution_delay_seconds)
    for observation in observations:
        maturity = contract.time_to_expiry(observation.event_ts)
        inputs = (
            float(observation.spot),
            float(contract.strike),
            maturity,
            rate,
            observation.annual_volatility,
            contract.option_type,
            dividend,
        )
        mark = Decimal(str(bsm_price(*inputs)))
        delta = Decimal(str(analytic_greeks(*inputs)["delta"]))
        received_nav = cash + mark * units + quantity * observation.spot
        if halt_ts is None and max_loss is not None and initial_cash - received_nav >= max_loss:
            halt_ts = observation.received_ts
            pending = None
        if (
            pending is not None
            and observation.event_ts > pending.reference_event_ts
            and observation.received_ts > pending.decision_ts
            and observation.event_ts >= pending.decision_ts + delay
        ):
            trade = pending.target - quantity
            notional = observation.spot * trade
            fee = abs(notional) * fee_bps / 10000
            reason = None
            if not 0 <= pending.target <= underlying_limit:
                reason = "UNDERLYING_LIMIT"
            elif quantity + trade < 0:
                reason = "OVERSELL"
            elif cash - notional - fee < 0:
                reason = "FUNDING_AT_FILL"
            if reason is not None:
                rejections.append(
                    HedgeRejection(
                        observation.received_ts, pending.decision_ts, pending.target, reason
                    )
                )
            else:
                if trade > 0:
                    basis += notional
                elif trade < 0:
                    removed = basis if -trade == quantity else basis * (-trade) / quantity
                    realized += -notional - removed
                    basis -= removed
                cash -= notional + fee
                quantity += trade
                fees += fee
                fills.append(
                    SyntheticHedgeFill(
                        pending.decision_ts,
                        observation.event_ts,
                        observation.received_ts,
                        trade,
                        observation.spot,
                        fee,
                        cash,
                        quantity,
                    )
                )
            pending = None
        if (
            halt_ts is None
            and max_loss is not None
            and initial_cash - (cash + mark * units + quantity * observation.spot) >= max_loss
        ):
            halt_ts = observation.received_ts
        if pending is None and halt_ts is None:
            target = int((-delta * units).to_integral_value(rounding=ROUND_HALF_EVEN))
            decision = HedgeDecision(
                observation.received_ts, observation.event_ts, observation.spot, delta, target
            )
            decisions.append(decision)
            if not 0 <= target <= underlying_limit:
                rejections.append(
                    HedgeRejection(
                        observation.received_ts, decision.decision_ts, target, "UNDERLYING_LIMIT"
                    )
                )
            elif target != quantity:
                pending = decision
        unrealized = (mark - initial_premium) * units + quantity * observation.spot - basis
        nav = cash + mark * units + quantity * observation.spot
        snapshots.append(
            HedgeSnapshot(
                observation.event_ts,
                observation.received_ts,
                observation.spot,
                mark,
                delta,
                quantity,
                delta * units + quantity,
                cash,
                nav,
                realized,
                unrealized,
                fees,
            )
        )
    unrealized = (mark - initial_premium) * units + quantity * observation.spot - basis
    nav = cash + mark * units + quantity * observation.spot
    return HedgeReport(
        initial_cash,
        cash,
        option_quantity,
        quantity,
        mark,
        nav,
        realized,
        unrealized,
        realized + unrealized,
        fees,
        tuple(decisions),
        tuple(fills),
        None if pending is None else pending.target,
        tuple(rejections),
        tuple(snapshots),
        halt_ts is not None,
        halt_ts,
    )
