from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest


def schedule_fields():
    return dict(
        version="fictional-v1",
        effective_from=date(2024, 1, 1),
        effective_to=date(2024, 12, 31),
        source="SYNTHETIC_NOT_INDIAN_LEGAL_RATES",
        synthetic=True,
    )


def test_schedule_is_frozen_explicitly_synthetic_and_defaults_to_zero_rates():
    from quantum.execution.costs import CostSchedule

    schedule = CostSchedule(**schedule_fields())
    for field in (
        "brokerage_bps",
        "stt_buy_bps",
        "stt_sell_bps",
        "exchange_bps",
        "sebi_bps",
        "stamp_buy_bps",
        "other_bps",
        "gst_rate",
    ):
        assert getattr(schedule, field) == Decimal("0")
        assert isinstance(getattr(schedule, field), Decimal)
    with pytest.raises(ValueError):
        schedule.brokerage_bps = Decimal("1")

    example = CostSchedule.synthetic_example()
    assert example.synthetic is True
    assert example.source == "SYNTHETIC_NOT_INDIAN_LEGAL_RATES"
    assert example.version
    assert example.effective_from == date(2000, 1, 1)
    assert example.effective_to == date(2099, 12, 31)
    assert example.brokerage_bps > 0
    assert CostSchedule.model_validate_json(example.model_dump_json()) == example


@pytest.mark.parametrize(
    "changes",
    [
        {"version": " "},
        {"source": "\t"},
        {"source": True},
        {"synthetic": "true"},
        {"synthetic": 1},
        {"synthetic": False},
        {"unknown_charge": 1},
        {"effective_to": date(2023, 12, 31)},
        {"brokerage_bps": -1},
        {"stt_buy_bps": True},
        {"stt_sell_bps": "NaN"},
        {"exchange_bps": float("inf")},
        {"sebi_bps": "-Infinity"},
        {"stamp_buy_bps": 10001},
        {"other_bps": "1e100"},
        {"gst_rate": "1.01"},
        {"gst_rate": -0.1},
        {"gst_rate": True},
    ],
)
def test_schedule_rejects_invalid_metadata_or_rates(changes):
    from quantum.execution.costs import CostSchedule

    with pytest.raises(ValueError):
        CostSchedule(**(schedule_fields() | changes))


def test_buy_sell_components_use_decimal_half_up_and_simplified_gst_base():
    from quantum.execution.costs import CostSchedule
    from quantum.execution.models import Side

    schedule = CostSchedule(
        **schedule_fields(),
        brokerage_bps="5",
        stt_buy_bps="10",
        stt_sell_bps="20",
        exchange_bps="15",
        sebi_bps="25",
        stamp_buy_bps="10",
        other_bps="5",
        gst_rate="0.1",
    )
    when = datetime(2024, 6, 3, 10, tzinfo=ZoneInfo("Asia/Kolkata"))
    buy = schedule.charges(1, "10", Side.BUY, when)
    assert buy == {
        "brokerage": Decimal("0.01"),
        "stt": Decimal("0.01"),
        "exchange": Decimal("0.02"),
        "sebi": Decimal("0.03"),
        "stamp": Decimal("0.01"),
        "other": Decimal("0.01"),
        "gst": Decimal("0.01"),
        "total": Decimal("0.10"),
    }
    sell = schedule.charges(1, 10.0, "SELL", when)
    assert sell == buy | {"stt": Decimal("0.02"), "stamp": Decimal("0.00")}
    assert all(
        isinstance(value, Decimal) and value.as_tuple().exponent == -2 for value in buy.values()
    )
    zero = CostSchedule(**schedule_fields()).charges(1, Decimal("10"), "BUY", when)
    assert set(zero) == set(buy)
    assert all(value == 0 for value in zero.values())


def test_effective_dates_are_inclusive_in_kolkata_not_utc():
    from quantum.execution.costs import CostSchedule

    schedule = CostSchedule(
        **(
            schedule_fields()
            | {
                "effective_from": date(2024, 1, 2),
                "effective_to": date(2024, 1, 2),
            }
        )
    )
    for when in (
        datetime(2024, 1, 1, 18, 30, tzinfo=UTC),
        datetime(2024, 1, 2, 18, 29, 59, tzinfo=UTC),
    ):
        assert schedule.charges(1, "100", "BUY", when)["total"] == Decimal("0.00")
    for when in (
        datetime(2024, 1, 1, 18, 29, 59, tzinfo=UTC),
        datetime(2024, 1, 2, 18, 30, tzinfo=UTC),
    ):
        with pytest.raises(ValueError, match="effective"):
            schedule.charges(1, "100", "SELL", when)


@pytest.mark.parametrize(
    "changes",
    [
        {"quantity": 0},
        {"quantity": -1},
        {"quantity": True},
        {"quantity": 1.5},
        {"quantity": "1"},
        {"price": 0},
        {"price": -1},
        {"price": True},
        {"price": "NaN"},
        {"price": float("inf")},
        {"price": "-Infinity"},
        {"price": "invalid"},
        {"side": "buy"},
        {"side": False},
        {"when": datetime(2024, 1, 2)},
        {"when": "2024-01-02T00:00:00Z"},
    ],
)
def test_charges_reject_invalid_fill_inputs(changes):
    from quantum.execution.costs import CostSchedule

    fields = dict(quantity=1, price="100", side="BUY", when=datetime(2024, 1, 2, tzinfo=UTC))
    with pytest.raises(ValueError):
        CostSchedule.synthetic_example().charges(**(fields | changes))
