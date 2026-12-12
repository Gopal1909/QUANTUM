import json

import pytest


def test_default_config_is_research_and_requires_aware_market_timezone():
    from quantum.config import QuantumConfig

    settings = QuantumConfig()
    assert settings.mode.value == "RESEARCH"
    assert settings.timezone == "Asia/Kolkata"
    assert settings.initial_cash > 0


@pytest.mark.safety
@pytest.mark.parametrize(
    "entry", [{"mode": "LIVE"}, {"mode": "LIVE_TRADING"}, {"live_enabled": True}]
)
def test_no_configuration_can_enable_live_trading(entry):
    from quantum.config import QuantumConfig

    with pytest.raises(ValueError):
        QuantumConfig.model_validate(entry)


def test_config_rejects_negative_cash_and_unknown_keys():
    from quantum.config import QuantumConfig

    with pytest.raises(ValueError):
        QuantumConfig(initial_cash=-1)
    with pytest.raises(ValueError):
        QuantumConfig(risk_disabled=True)


def test_toml_loading_round_trip(tmp_path):
    from quantum.config import load_config

    path = tmp_path / "quantum.toml"
    path.write_text('mode = "BACKTEST"\ninitial_cash = 100000\n', encoding="utf-8")
    config = load_config(path)
    assert config.mode.value == "BACKTEST"
    assert config.initial_cash == 100000
    assert json.loads(config.model_dump_json())["mode"] == "BACKTEST"
