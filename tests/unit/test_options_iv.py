"""Inversion tests exercise actual BSM prices and independently known premiums."""

import importlib
import importlib.util

import pytest

from quantum.research.options.pricing import bsm_price, price_bounds


def solve(*args, **kwargs):
    name = "quantum.research.options.implied_volatility"
    assert importlib.util.find_spec(name) is not None, "IV solver is not implemented"
    return importlib.import_module(name).implied_volatility(*args, **kwargs)


@pytest.mark.parametrize("kind,price", [("CALL", 10.450583572185565), ("PUT", 5.573526022256971)])
def test_iv_inverts_independent_bsm_benchmarks(kind, price):
    result = solve(price, 100, 100, 1, 0.05, kind)
    assert result["converged"] is True
    assert result["status"] == "converged"
    assert result["volatility"] == pytest.approx(0.2, abs=1e-10)
    assert abs(result["residual"]) < 1e-9
    assert result["model_price"] == pytest.approx(price, abs=1e-9)
    assert 0 < result["iterations"] <= 100
    assert result["bounds"] == price_bounds(100, 100, 1, 0.05, kind)


@pytest.mark.parametrize("sigma", [0.03, 0.3, 1.2, 7.5])
def test_call_put_parity_premiums_produce_same_iv_with_signed_carry(sigma):
    call = bsm_price(95, 100, 0.7, -0.03, sigma, "CALL", -0.01)
    put = bsm_price(95, 100, 0.7, -0.03, sigma, "PUT", -0.01)
    for premium, kind in [(call, "CALL"), (put, "PUT")]:
        result = solve(premium, 95, 100, 0.7, -0.03, kind, -0.01)
        assert result["converged"]
        assert result["volatility"] == pytest.approx(sigma, abs=1e-8)
        assert abs(result["residual"]) < 1e-8


@pytest.mark.parametrize("kind", ["CALL", "PUT"])
def test_zero_volatility_lower_bound_is_explicit_boundary(kind):
    lower, _ = price_bounds(100, 105, 1, -0.03, kind, 0.02)
    result = solve(lower, 100, 105, 1, -0.03, kind, 0.02)
    assert result["status"] == "lower_bound"
    assert result["converged"] is True
    assert result["volatility"] == 0
    assert result["model_price"] == lower
    assert result["residual"] == 0
    assert result["iterations"] == 0


@pytest.mark.parametrize("kind", ["CALL", "PUT"])
def test_upper_asymptote_has_no_finite_iv(kind):
    _, upper = price_bounds(100, 105, 1, 0.03, kind, 0.02)
    result = solve(upper, 100, 105, 1, 0.03, kind, 0.02)
    assert result["status"] == "upper_bound"
    assert result["volatility"] is None
    assert not result["converged"]
    assert result["iterations"] == 0


@pytest.mark.parametrize(
    "spot,strike,time,kind",
    [
        (100, 95, 0, "CALL"),
        (100, 105, 0, "PUT"),
        (0, 100, 1, "PUT"),
        (100, 0, 1, "CALL"),
        (0, 0, 1, "CALL"),
    ],
)
def test_expiry_or_zero_notional_is_not_identifiable(spot, strike, time, kind):
    premium = bsm_price(spot, strike, time, 0.05, 0.2, kind)
    result = solve(premium, spot, strike, time, 0.05, kind)
    assert result["status"] == "not_identifiable"
    assert result["volatility"] is None
    assert not result["converged"]
    assert result["model_price"] == premium
    assert result["residual"] == 0


def test_maximum_volatility_without_a_bracket_is_not_success():
    premium = bsm_price(100, 100, 1, 0.03, 1)
    result = solve(premium, 100, 100, 1, 0.03, max_volatility=0.4)
    assert result["status"] == "no_bracket"
    assert result["volatility"] is None
    assert not result["converged"]
    assert result["model_price"] == bsm_price(100, 100, 1, 0.03, 0.4)
    assert result["residual"] < 0


def test_iteration_exhaustion_reports_nonconvergence():
    premium = bsm_price(100, 105, 1, 0.03, 0.37)
    result = solve(premium, 100, 105, 1, 0.03, max_iterations=1)
    assert result["status"] == "non_converged"
    assert not result["converged"]
    assert result["volatility"] is None
    assert result["iterations"] == 1
    assert result["residual"] == result["model_price"] - premium


def test_exact_maximum_volatility_root_has_zero_iteration_boundary():
    premium = bsm_price(100, 100, 1, 0, 0.4)
    result = solve(premium, 100, 100, 1, 0, max_volatility=0.4, max_iterations=1)
    assert result["converged"]
    assert result["volatility"] == 0.4
    assert result["iterations"] == 0


@pytest.mark.parametrize(
    "spot,strike,time,sigma,kind",
    [
        (100, 100, 1e-12, 0.2, "CALL"),
        (100, 150, 0.01, 0.8, "CALL"),
        (150, 100, 0.01, 0.8, "PUT"),
    ],
)
def test_identifiable_near_expiry_and_deep_otm_premiums_converge(spot, strike, time, sigma, kind):
    premium = bsm_price(spot, strike, time, 0, sigma, kind)
    result = solve(premium, spot, strike, time, 0, kind)
    assert result["converged"]
    assert result["volatility"] == pytest.approx(sigma, abs=1e-8)
    assert abs(result["residual"]) < premium * 1e-8


def test_interior_deep_itm_price_plateau_is_not_precise_iv():
    premium = bsm_price(200, 100, 0.1, 0, 0.4)
    result = solve(premium, 200, 100, 0.1, 0)
    assert result["status"] == "precision_limit"
    assert not result["converged"]
    assert result["volatility"] is None
    assert result["limitations"]


def test_lower_boundary_discloses_positive_volatility_rounding_ambiguity():
    premium = bsm_price(200, 100, 0.01, 0, 0.2)
    result = solve(premium, 200, 100, 0.01, 0)
    assert result["status"] == "lower_bound"
    assert result["volatility"] == 0
    assert any("positive volatility" in text for text in result["limitations"])


def test_coarse_xtol_may_not_claim_success_with_material_price_residual():
    premium = bsm_price(100, 100, 1, 0, 0.37)
    result = solve(premium, 100, 100, 1, 0, xtol=2)
    assert result["status"] == "precision_limit"
    assert not result["converged"]
    assert result["volatility"] is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("price", -1),
        ("price", True),
        ("price", float("nan")),
        ("price", float("inf")),
        ("price", "10"),
        ("spot", -1),
        ("strike", -1),
        ("time", -1),
        ("spot", True),
        ("rate", True),
        ("dividend", False),
        ("option_type", "call"),
        ("max_volatility", True),
        ("max_volatility", 0),
        ("max_volatility", -1),
        ("max_volatility", float("inf")),
        ("xtol", True),
        ("xtol", 0),
        ("xtol", -1),
        ("xtol", float("nan")),
        ("xtol", "small"),
        ("max_iterations", True),
        ("max_iterations", 0),
        ("max_iterations", -1),
        ("max_iterations", 1.5),
        ("max_iterations", 10001),
    ],
)
def test_invalid_inputs_raise_value_error_even_at_boundaries(field, value):
    args = dict(price=0, spot=100, strike=100, time=0, rate=0)
    args[field] = value
    with pytest.raises(ValueError):
        solve(**args)


@pytest.mark.parametrize("premium", [-1e-15, 100.00000000000001])
def test_outside_bounds_premiums_are_never_clipped(premium):
    with pytest.raises(ValueError, match="bounds"):
        solve(premium, 100, 100, 1, 0)


def test_positive_lower_bound_nearest_float_below_is_rejected():
    import math

    lower, _ = price_bounds(150, 100, 1, 0.05)
    with pytest.raises(ValueError, match="bounds"):
        solve(math.nextafter(lower, -math.inf), 150, 100, 1, 0.05)


def test_expiry_inconsistent_premium_is_rejected_not_unidentifiable():
    with pytest.raises(ValueError, match="bounds"):
        solve(1, 100, 100, 0, 0)
