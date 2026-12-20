"""Logging setup: readable text locally, one JSON object per line on Cloud Run.

Cloud Logging turns a line that is one JSON object into an entry with searchable
fields (`jsonPayload.latency_ms>60000`), and reads `severity` as the log level.

To add fields to a line, use our own `fields` convention:
    logger.info("agent_run", extra={"fields": {"latency_ms": 1234}})
Python copies whatever is in `extra` onto the log record; the formatters read it back.
Never put user content (prompts, recipes, notes) in a message or in fields.
"""

import json
import logging
import os
import sys


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {**getattr(record, "fields", {}), "severity": record.levelname,
                 "message": record.getMessage(), "logger": record.name}
        if record.exc_info:
            entry["message"] += "\n" + self.formatException(record.exc_info)
        return json.dumps(entry, default=str)  # escapes newlines, so always one line


def setup_logging() -> None:
    """Called once, when main.py is imported."""
    handler = logging.StreamHandler(sys.stdout)
    if "K_SERVICE" in os.environ:  # set by Cloud Run itself, never locally
        handler.setFormatter(JsonFormatter())
        # uvicorn logs crashes in any route ("Exception in ASGI application") through
        # its own plain-text handler. Send those through ours instead, so a traceback
        # is one ERROR entry. (uvicorn sets up its logging before it imports our app.)
        uvicorn_logger = logging.getLogger("uvicorn")
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    else:
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s %(fields)s",
                                               defaults={"fields": ""}))
    # Libraries: warnings only (less noise, and no chance of prompts in ADK's own logs).
    logging.basicConfig(level=logging.WARNING, handlers=[handler], force=True)
    logging.getLogger("food_app").setLevel(logging.INFO)  # our loggers: everything
