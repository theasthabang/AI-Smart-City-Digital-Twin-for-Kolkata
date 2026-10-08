"""Structured logging: one JSON object per line, easy to read with `jq` or ship to a log tool."""
import json
import logging
import sys
from datetime import datetime, timezone


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            # Timestamps are UTC, like everywhere else in the project.
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "event": record.getMessage(),   # a short event name such as "batch" or "dead_letter"
            **getattr(record, "fields", {}),  # the structured data attached with log(..., extra=fields(...))
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def fields(**data) -> dict:
    """Usage: log.info("batch", extra=fields(size=200, inserted=198))"""
    return {"fields": data}


def setup_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)