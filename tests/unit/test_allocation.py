import numpy as np
import pytest


def test_allocations_preserve_constraints_and_leave_unallocated_cash():
    from quantum.portfolio.allocation import allocate

    returns = np.random.default_rng(22).normal(size=(180, 3)) * [0.01, 0.02, 0.03]
    for method in ["equal_weight", "inverse_volatility", "minimum_variance"]:
        weights = allocate(returns, method=method, max_weight=0.4, gross_limit=0.9)
        assert weights.shape == (3,)
        assert np.isfinite(weights).all()
        assert (weights >= 0).all()
        assert weights.max() <= 0.40000001
        assert weights.sum() == pytest.approx(0.9, abs=1e-6)
    inv = allocate(returns, method="inverse_volatility")
    assert inv[0] > inv[1] > inv[2]
    assert allocate(returns, method="equal_weight", max_weight=0.2).sum() == pytest.approx(0.6)


@pytest.mark.parametrize(
    "returns,kwargs",
    [
        ([[1, np.nan], [2, 3]], {}),
        ([[1, 1], [1, 1]], {"method": "minimum_variance"}),
        ([[1, 2]], {}),
        ([[1, 2], [3, 4]], {"max_weight": -0.1}),
        ([[1, 2], [3, 4]], {"gross_limit": 2}),
        ([[1, 2], [3, 4]], {"method": "magic"}),
    ],
)
def test_allocations_refuse_bad_inputs_and_unavailable_methods(returns, kwargs):
    from quantum.portfolio.allocation import allocate

    with pytest.raises(ValueError):
        allocate(np.asarray(returns), **kwargs)
