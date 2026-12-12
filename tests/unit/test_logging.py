import json
import logging


def test_structured_logging_has_timestamp_level_event_and_context():
    from quantum.monitoring.logging import JsonFormatter

    record = logging.LogRecord("quantum.data", logging.WARNING, __file__, 1, "data_gap", (), None)
    record.context = {"instrument": "NSE:SYNTH_A", "missing_count": 2}
    result = json.loads(JsonFormatter().format(record))
    assert result["level"] == "WARNING"
    assert result["event"] == "data_gap"
    assert result["logger"] == "quantum.data"
    assert result["timestamp"].endswith("+00:00")
    assert result["context"]["missing_count"] == 2


def test_structured_logging_redacts_secret_fields():
    from quantum.monitoring.logging import JsonFormatter

    record = logging.LogRecord("quantum", logging.INFO, __file__, 1, "broker_failure", (), None)
    record.context = {"api_key": "do-not-log", "nested": {"password": "also-private"}, "count": 1}
    result = JsonFormatter().format(record)
    assert "do-not-log" not in result
    assert "also-private" not in result
    assert json.loads(result)["context"]["count"] == 1
