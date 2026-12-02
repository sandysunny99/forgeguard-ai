"""Hash-chained, append-only audit log (JSON Lines).

Each record stores the SHA-256 of the previous record, so editing, deleting or
reordering any earlier line breaks the chain. ``verify`` returns the index of the
first bad record, or ``None`` when the chain is intact.

This protects against silent edits by ForgeGuard's own components. It does not stop
someone with write access from rewriting the whole file; for that, copy the latest
head hash somewhere else (for example the thesis appendix or a signed git tag).
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

GENESIS = "0" * 64


def _canonical(obj: dict[str, Any]) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()


def record_hash(prev_hash: str, body: dict[str, Any]) -> str:
    return hashlib.sha256(prev_hash.encode() + _canonical(body)).hexdigest()


class AuditLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._head = self._read_head()

    def _read_head(self) -> str:
        if not self.path.exists() or self.path.stat().st_size == 0:
            return GENESIS
        last = self.path.read_text().rstrip("\n").split("\n")[-1]
        return json.loads(last)["hash"]

    @property
    def head(self) -> str:
        return self._head

    def append(self, actor: str, event: str, **data: Any) -> str:
        with self._lock:
            body = {"ts": time.time(), "actor": actor, "event": event, "data": data}
            h = record_hash(self._head, body)
            line = {"prev": self._head, "hash": h, **body}
            with self.path.open("a") as f:
                f.write(json.dumps(line, sort_keys=True, default=str) + "\n")
            self._head = h
            return h


def verify(path: str | Path) -> int | None:
    """Return the index of the first record that breaks the chain, or None if intact."""
    prev = GENESIS
    p = Path(path)
    if not p.exists():
        return None
    for i, raw in enumerate(p.read_text().splitlines()):
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError:
            return i
        body = {k: rec[k] for k in ("ts", "actor", "event", "data") if k in rec}
        if rec.get("prev") != prev or rec.get("hash") != record_hash(prev, body):
            return i
        prev = rec["hash"]
    return None
