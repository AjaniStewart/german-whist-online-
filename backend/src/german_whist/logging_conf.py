"""Structured logging for post-hoc rule-bug debugging.

Every state-changing event is logged with the room id and a per-room monotonically
increasing sequence number, so a game can be reconstructed from the logs after the fact.
"""

from __future__ import annotations

import logging
from itertools import count
from typing import Any

_configured = False


def configure_logging(level: int = logging.INFO) -> None:
    global _configured
    if _configured:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s %(message)s",
            datefmt="%H:%M:%S",
        )
    )
    root = logging.getLogger("german_whist")
    root.setLevel(level)
    root.addHandler(handler)
    root.propagate = False
    _configured = True


class RoomLogger:
    """Per-room logger that stamps each event with the room id and a sequence number."""

    def __init__(self, room_code: str) -> None:
        self.room_code = room_code
        self._seq = count(1)
        self._log = logging.getLogger("german_whist.room")

    def event(self, event: str, **fields: Any) -> int:
        seq = next(self._seq)
        extra = " ".join(f"{k}={v}" for k, v in fields.items())
        self._log.info("room=%s seq=%d %s %s", self.room_code, seq, event, extra)
        return seq
