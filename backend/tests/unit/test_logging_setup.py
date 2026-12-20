"""JsonFormatter: what Cloud Logging receives."""

import json
import logging
import sys

from backend.app.logging_setup import JsonFormatter


def record(exc_info=None, **extra) -> logging.LogRecord:
    return logging.getLogger("food_app.test").makeRecord(
        "food_app.test", logging.ERROR, "f.py", 1, "agent_run", (), exc_info, extra=extra)


def test_fields_become_top_level_keys():
    entry = json.loads(JsonFormatter().format(record(fields={"latency_ms": 12})))
    assert entry == {"severity": "ERROR", "message": "agent_run",
                     "logger": "food_app.test", "latency_ms": 12}


def test_a_traceback_stays_on_one_line():
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        line = JsonFormatter().format(record(exc_info=sys.exc_info()))
    assert "\n" not in line
    assert "RuntimeError: boom" in json.loads(line)["message"]
