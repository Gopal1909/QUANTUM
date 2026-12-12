"""Separate, synthetic funded-long-options research accounting; never a broker.

Premiums are per underlying unit, quantities are contracts (multiples of lot_size).
Fees are explicit synthetic per-fill amounts, not an exchange/tax fee schedule.
European cash expiry requires an explicit synthetic underlying observation.
Assignment, shorts, margin and financing are unsupported.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Context, Decimal, DecimalException, localcontext
from functools import wraps

from quantum.data.models import _require_action_microseconds
from quantum.research.options.models import OptionContract


def _accounting(method):
    """Bounded arithmetic independent of caller precision/traps.

    Weighted basis allocation uses 96 significant digits, ROUND_HALF_EVEN; final
    close removes the stored residual basis, not an exact rational basis. Inputs
    have <=24 digits, exponents +/-12, and quantities <=1e6. Precision is relative
    to operand scale: there is NO universal absolute sub-1e-70 P&L error bound.

    Each rounded operation contributes at most half an ulp of its exact result
    (ulp(x) = 10**(floor(log10(abs(x))) - 95), for nonzero normal x).
    Propagate those errors through later operations and accumulate them over the
    actual fill/valuation history; cancellation can magnify relative P&L error.
    For the three-fill BUY 1 / BUY 2 / SELL 1 trace and one remaining-position
    snapshot, a conservative absolute comparison tolerance is 32 * ulp(S), with
    S = max(1, initial cash, cumulative absolute turnover, marked market value).
    This scale-aware bound covers monetary outputs and the NAV identity residual
    for that trace, not arbitrary histories. Longer histories need their own
    accumulated error budget; comparisons must not use the caller's low-precision
    context. No currency quantization or exact-rational accounting is promised.
    """

    @wraps(method)
    def run(*args, **kwargs):
        try:
            with localcontext(Context(prec=96, rounding=ROUND_HALF_EVEN)):
                return method(*args, **kwargs)
        except DecimalException as exc:
            raise ValueError("Decimal accounting capacity exceeded") from exc

    return run


def _decimal(value, name):
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise ValueError(f"{name} requires finite nonnegative Decimal")
    if len(value.as_tuple().digits) > 24 or abs(value.as_tuple().exponent) > 12:
        raise ValueError(f"{name} exceeds Decimal resource limit")
    return value


def _text(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError(f"{name} requires nonblank string of at most 256 characters")
    return value


def _time(value):
    _require_action_microseconds(value)
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp requires aware datetime")
    return value.astimezone(UTC)


def _contract(value):
    if not isinstance(value, OptionContract):
        raise ValueError("contract requires OptionContract")
    _text(value.contract_id, "contract_id")
    _text(value.underlying, "underlying")
    for name in ("strike", "multiplier", "tick_size"):
        _decimal(getattr(value, name), name)
    return OptionContract.model_validate(value.model_dump())


@dataclass(frozen=True)
class OptionPosition:
    contract: OptionContract
    quantity: int
    average_cost: Decimal
    cost_basis: Decimal


@dataclass(frozen=True)
class OptionMark:
    """Explicit synthetic premium, never an observed quote or BSM output.

    timestamp is the economic observation instant; available_at is knowledge time.
    Mark prices need not follow execution ticks (e.g. an explicitly synthetic mid).
    Observed and theoretical evidence will require separate future interfaces.
    """

    contract: OptionContract
    premium: Decimal
    timestamp: datetime
    available_at: datetime
    source: str
    evidence_class: str

    def __post_init__(self):
        object.__setattr__(self, "contract", _contract(self.contract))
        object.__setattr__(self, "timestamp", _time(self.timestamp))
        object.__setattr__(self, "available_at", _time(self.available_at))
        _decimal(self.premium, "mark premium")
        _text(self.source, "source")
        if self.evidence_class != "SYNTHETIC":
            raise ValueError("only explicit SYNTHETIC marks supported")
        if self.available_at < self.timestamp or self.timestamp >= self.contract.expiry:
            raise ValueError("invalid mark observation/availability/expiry times")


@dataclass(frozen=True)
class SettlementObservation:
    """Explicit synthetic underlying expiry price, not a premium or cached mark."""

    underlying: str
    currency: str
    price: Decimal
    observation_timestamp: datetime
    available_at: datetime
    source: str
    evidence_class: str

    def __post_init__(self):
        _text(self.underlying, "underlying")
        if not isinstance(self.currency, str) or not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("currency requires three uppercase letters")
        _decimal(self.price, "settlement price")
        _text(self.source, "source")
        if self.evidence_class != "SYNTHETIC":
            raise ValueError("only explicit SYNTHETIC settlement observations supported")
        object.__setattr__(self, "observation_timestamp", _time(self.observation_timestamp))
        object.__setattr__(self, "available_at", _time(self.available_at))
        if self.available_at < self.observation_timestamp:
            raise ValueError("availability precedes observation")


@dataclass(frozen=True)
class DerivativesSnapshot:
    as_of: datetime
    initial_cash: Decimal
    currency: str
    cash: Decimal
    nav: Decimal
    realized_gross: Decimal
    unrealized_gross: Decimal
    total_fees: Decimal
    positions: tuple[OptionPosition, ...]
    marks: tuple[OptionMark, ...]
    evidence_class: str = "SYNTHETIC_SIMULATION"


class DerivativesLedger:
    """Explicit synthetic capital; no relationship to portfolio.Account or RiskGate."""

    def __init__(
        self,
        initial_cash: Decimal,
        currency: str = "INR",
        *,
        synthetic: bool = False,
        max_fills: int = 100000,
        max_contracts: int = 1000,
        max_quantity: int = 1000000,
    ):
        if synthetic is not True:
            raise ValueError("explicit synthetic=True required")
        _decimal(initial_cash, "initial_cash")
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("currency requires three uppercase letters")
        for limit in (max_fills, max_contracts, max_quantity):
            if type(limit) is not int or not 0 < limit <= 1000000:
                raise ValueError("resource limit must be integer in [1, 1000000]")
        self._limits = max_fills, max_contracts, max_quantity
        self._contracts: dict[str, OptionContract] = {}
        self._last_fill: datetime | None = None
        self._initial_cash = initial_cash
        self._cash = initial_cash
        self._currency = currency
        self._positions: dict[str, OptionPosition] = {}
        self._fees = Decimal(0)
        self._realized = Decimal(0)
        self._fills: dict[str, tuple] = {}
        self._settlements: dict[str, tuple] = {}
        self._settled: set[str] = set()

    @property
    def synthetic(self) -> bool:
        return True

    @property
    def currency(self) -> str:
        return self._currency

    @property
    def initial_cash(self) -> Decimal:
        return self._initial_cash

    @property
    def cash(self) -> Decimal:
        return self._cash

    @property
    def total_fees(self) -> Decimal:
        return self._fees

    @property
    def realized_gross(self) -> Decimal:
        return self._realized

    @property
    def positions(self) -> dict[str, OptionPosition]:
        return dict(self._positions)

    @_accounting
    def apply_fill(self, fill_id, *, contract, side, quantity, premium, fees, timestamp, source):
        """Return True for a committed synthetic fill, False for exact validated replay.

        Failed fills never consume IDs. Prices and fees require Decimal, including zero.
        Only European cash contracts are admitted; use settle for explicit expiry events.
        """
        _text(fill_id, "fill_id")
        _text(source, "source")
        contract = _contract(contract)
        timestamp = _time(timestamp)
        _decimal(premium, "premium")
        _decimal(fees, "fees")
        if side not in ("BUY", "SELL"):
            raise ValueError("side requires BUY or SELL; shorts unsupported")
        if type(quantity) is not int or quantity <= 0 or quantity % contract.lot_size:
            raise ValueError("quantity requires positive integral contract lots")
        if contract.currency != self.currency:
            raise ValueError("cross currency unsupported")
        if contract.exercise_style != "EUROPEAN" or contract.settlement != "CASH":
            raise ValueError("only EUROPEAN CASH contracts supported")
        if timestamp >= contract.expiry:
            raise ValueError("expired fill; settlement unsupported")
        if premium % contract.tick_size:
            raise ValueError("premium violates tick")
        payload = (contract, side, quantity, premium, fees, timestamp, source)
        if fill_id in self._fills:
            if self._fills[fill_id] != payload:
                raise ValueError("conflicting fill payload")
            return False
        if fill_id in self._settlements:
            raise ValueError("event ID collision with settlement")
        if contract.contract_id in self._settled:
            raise ValueError("settled contract cannot reopen")
        max_fills, max_contracts, max_quantity = self._limits
        if len(self._fills) >= max_fills or quantity > max_quantity:
            raise ValueError("fill resource limit exceeded")
        known = self._contracts.get(contract.contract_id)
        if known is not None and known != contract:
            raise ValueError("conflicting contract metadata")
        if known is None and len(self._contracts) >= max_contracts:
            raise ValueError("contract resource limit exceeded")
        if self._last_fill is not None and timestamp < self._last_fill:
            raise ValueError("fills must be chronological")
        old = self._positions.get(contract.contract_id)
        held = old.quantity if old else 0
        basis = old.cost_basis if old else Decimal(0)
        turnover = premium * quantity * contract.multiplier
        if side == "BUY":
            count = held + quantity
            if count > max_quantity:
                raise ValueError("position quantity limit exceeded")
            new_basis = basis + turnover
            cash = self.cash - turnover - fees
            realized = self._realized
        else:
            if quantity > held:
                raise ValueError("short positions unsupported")
            count = held - quantity
            removed = basis if count == 0 else basis * quantity / held
            new_basis = basis - removed
            cash = self.cash + turnover - fees
            realized = self._realized + turnover - removed
        if cash < 0:
            raise ValueError("insufficient cash including fees")
        position = (
            OptionPosition(contract, count, new_basis / (count * contract.multiplier), new_basis)
            if count
            else None
        )
        total_fees = self._fees + fees
        self._cash, self._realized, self._fees = cash, realized, total_fees
        if position:
            self._positions[contract.contract_id] = position
        else:
            self._positions.pop(contract.contract_id, None)
        self._fills[fill_id] = payload
        self._contracts[contract.contract_id] = contract
        self._last_fill = timestamp
        return True

    @_accounting
    def settle(self, settlement_id, contract_id, observation, *, as_of, fees):
        """Cash-settle the entire held quantity from an explicit expiry observation."""
        _text(settlement_id, "settlement_id")
        _text(contract_id, "contract_id")
        _decimal(fees, "fees")
        as_of = _time(as_of)
        if not isinstance(observation, SettlementObservation):
            raise ValueError("observation requires SettlementObservation")
        observation = SettlementObservation(
            observation.underlying,
            observation.currency,
            observation.price,
            observation.observation_timestamp,
            observation.available_at,
            observation.source,
            observation.evidence_class,
        )
        payload = (contract_id, observation, as_of, fees)
        if settlement_id in self._fills:
            raise ValueError("event ID collision with fill")
        if settlement_id in self._settlements:
            if self._settlements[settlement_id] != payload:
                raise ValueError("conflicting settlement payload")
            return False
        position = self._positions.get(contract_id)
        if position is None:
            raise ValueError("settlement requires held position")
        contract = _contract(position.contract)
        if contract.exercise_style != "EUROPEAN" or contract.settlement != "CASH":
            raise ValueError("only EUROPEAN CASH contracts supported")
        if observation.underlying != contract.underlying or observation.currency != self.currency:
            raise ValueError("settlement underlying/currency mismatch")
        if observation.observation_timestamp != contract.expiry:
            raise ValueError("settlement observation must be exactly at expiry")
        if as_of < contract.expiry or observation.available_at > as_of:
            raise ValueError("settlement before expiry or observation unavailable")
        if self._last_fill is not None and as_of < self._last_fill:
            raise ValueError("events must be chronological")
        intrinsic = max(
            Decimal(0),
            observation.price - contract.strike
            if contract.option_type == "CALL"
            else contract.strike - observation.price,
        )
        proceeds = intrinsic * position.quantity * contract.multiplier
        cash = self.cash + proceeds - fees
        if cash < 0:
            raise ValueError("insufficient cash including settlement fees")
        realized = self._realized + proceeds - position.cost_basis
        total_fees = self._fees + fees
        self._cash, self._realized, self._fees = cash, realized, total_fees
        del self._positions[contract_id]
        self._settlements[settlement_id] = payload
        self._settled.add(contract_id)
        self._last_fill = as_of
        return True

    @_accounting
    def snapshot(
        self, *, as_of: datetime, marks: list[OptionMark], max_age: timedelta
    ) -> DerivativesSnapshot:
        """Value current holdings only, not a historical state replay.

        Require exactly one complete fresh known mark per holding. At or after
        expiry refuse valuation: never invent liquidation or automatic settlement.
        Snapshots do not cache marks or mutate the ledger.
        """
        as_of = _time(as_of)
        if not isinstance(max_age, timedelta) or max_age < timedelta(0):
            raise ValueError("max_age requires nonnegative timedelta")
        if self._last_fill is not None and as_of < self._last_fill:
            raise ValueError("snapshot precedes latest fill")
        if not isinstance(marks, (list, tuple)) or len(marks) != len(self._positions):
            raise ValueError("require complete exact mark coverage")
        checked = {}
        for item in marks:
            if not isinstance(item, OptionMark):
                raise ValueError("marks require OptionMark")
            item = OptionMark(
                item.contract,
                item.premium,
                item.timestamp,
                item.available_at,
                item.source,
                item.evidence_class,
            )
            key = item.contract.contract_id
            if key in checked or key not in self._positions:
                raise ValueError("duplicate or unheld mark")
            position = self._positions[key]
            if as_of >= position.contract.expiry:
                raise ValueError("expiry settlement unsupported")
            if item.contract != position.contract:
                raise ValueError("mark contract metadata mismatch")
            if item.timestamp > as_of or item.available_at > as_of:
                raise ValueError("future mark unavailable")
            if as_of - item.timestamp > max_age:
                raise ValueError("stale mark")
            checked[key] = item
        market_value = sum(
            (
                checked[key].premium * pos.quantity * pos.contract.multiplier
                for key, pos in self._positions.items()
            ),
            Decimal(0),
        )
        basis = sum((pos.cost_basis for pos in self._positions.values()), Decimal(0))
        return DerivativesSnapshot(
            as_of,
            self.initial_cash,
            self.currency,
            self.cash,
            self.cash + market_value,
            self.realized_gross,
            market_value - basis,
            self.total_fees,
            tuple(self._positions[key] for key in sorted(checked)),
            tuple(checked[key] for key in sorted(checked)),
        )
