"""Logging configuration with an in-memory ring buffer of recent errors for the
admin error-monitoring screen. Use an external APM (e.g. Sentry) in production
for durable error tracking."""
from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timezone

_RECENT: deque[dict] = deque(maxlen=200)


class RingBufferHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            _RECENT.append({
                "time": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage()[:1000],
            })
        except Exception:  # pragma: no cover
            pass


def configure_logging() -> None:
    root = logging.getLogger()
    if any(isinstance(h, RingBufferHandler) for h in root.handlers):
        return
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    h = RingBufferHandler(level=logging.WARNING)
    root.addHandler(h)


def recent_errors() -> list[dict]:
    return list(reversed(_RECENT))
