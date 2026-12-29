"""Traçabilité : journal des actions, observations et sources de chaque question."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime

from src.config import LOG_DIR


class Tracer:
    def __init__(self, on_event=None):
        self.trace_id = uuid.uuid4().hex[:12]
        self.events: list[dict] = []
        self.on_event = on_event
        self._start = time.perf_counter()

    def log(self, kind: str, actor: str, message: str, **data) -> None:
        event = {"t": round(time.perf_counter() - self._start, 2), "kind": kind,
                 "actor": actor, "message": message, **data}
        self.events.append(event)
        if self.on_event:
            self.on_event(event)

    def save(self, record: dict, directory=LOG_DIR) -> None:
        """Ajoute la trace complète au journal JSONL du jour (échec silencieux)."""
        try:
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / f"traces-{datetime.now():%Y-%m-%d}.jsonl"
            line = {"trace_id": self.trace_id, "timestamp": datetime.now().isoformat(timespec="seconds"),
                    **record, "events": self.events}
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
        except OSError:
            pass
