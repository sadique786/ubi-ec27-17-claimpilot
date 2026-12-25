"""JSON logs on standard output: one object per line (NFR-2).

Every line has time, level, logger, message and, inside a request, request_id. Extra
values go in through log.info("...", extra={"fields": {...}}). Never pass request
bodies, query strings, tokens or passwords: a log is read by more people than the data.
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

# Each request runs in its own context, so concurrent requests never see each other's id.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        # json.dumps escapes line breaks, so user input can never forge a second log line.
        return json.dumps(line, default=str)


def configure_logging(level: str) -> None:
    """Send every logger, uvicorn's included, through one JSON handler. Safe to repeat."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if isinstance(handler.formatter, JsonFormatter):
            root.removeHandler(handler)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level.upper())

    # uvicorn installs plain-text handlers before it calls create_app.
    for name in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
    # Its access log prints the full query string; our request line replaces it.
    logging.getLogger("uvicorn.access").disabled = True
