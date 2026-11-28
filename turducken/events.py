"""Event bus. Every interesting thing that happens at the dinner table becomes an
event. Events are appended to a JSONL file (so any run can be replayed later)
and fanned out to live dashboard subscribers over Server-Sent Events."""

from __future__ import annotations

import json
import queue
import threading
import time
from pathlib import Path
from typing import Any


class EventBus:
    def __init__(self, log_path: Path | None = None):
        self._subs: list[queue.Queue] = []
        self._lock = threading.Lock()
        self._history: list[dict[str, Any]] = []
        self._log_path = log_path
        self._t0 = time.time()
        if log_path:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text("")

    def emit(self, kind: str, **data: Any) -> dict[str, Any]:
        ev = {"t": round(time.time() - self._t0, 3), "kind": kind, **data}
        with self._lock:
            self._history.append(ev)
            if self._log_path:
                with self._log_path.open("a") as f:
                    f.write(json.dumps(ev, default=str) + "\n")
            for q in list(self._subs):
                q.put(ev)
        return ev

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        with self._lock:
            for ev in self._history:
                q.put(ev)
            self._subs.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)

    @property
    def history(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._history)


class NullBus(EventBus):
    def __init__(self):
        super().__init__(None)
