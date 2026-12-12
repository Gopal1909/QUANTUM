def test_market_making_is_a_regular_distributable_package():
    import quantum.strategies.market_making as package

    assert package.__file__ is not None
    assert package.__file__.endswith("__init__.py")
