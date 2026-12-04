"""Read-only tool registry for the investigating agents.

Rules (lab-safety skill, OWASP Agentic ASI02 tool misuse):

* Every tool is a query. A tool whose name or description suggests a write, kill,
  isolate or block is refused at registration.
* Each tool's name + description + parameter list is hashed. The set of hashes is pinned
  in ``configs/tool_manifest.json``; at start-up the registry refuses to run if a tool was
  added, removed or its description changed (a "rug pull" or poisoned description).
* Every call is counted against the case budget and written to the audit log.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from forgeguard.watchdog.audit import AuditLog

WRITE_WORDS = re.compile(
    r"\b(write|set|put|post|delete|update|insert|kill|stop|isolate|block|reset|restart|"
    r"execute|exec|shell|command|send)\b|_(write|set|delete|kill|block)\b|^(write|set|delete)_",
    re.IGNORECASE,
)

# The eight phase-2 tools (get_host_events is a stretch goal).
PLANNED_TOOLS = [
    "query_timeseries", "get_modbus_writes", "get_device_card", "get_sensor_profile",
    "get_maintenance_history", "search_knowledge", "get_attack_technique", "get_similar_cases",
]


class ToolRefused(Exception):
    pass


class BudgetExceeded(Exception):
    pass


@dataclass
class Tool:
    name: str
    description: str
    fn: Callable[..., Any]

    @property
    def params(self) -> list[str]:
        return list(inspect.signature(self.fn).parameters)

    @property
    def required(self) -> list[str]:
        return [n for n, p in inspect.signature(self.fn).parameters.items() if p.default is inspect.Parameter.empty]

    @property
    def digest(self) -> str:
        raw = json.dumps([self.name, self.description, self.params])
        return hashlib.sha256(raw.encode()).hexdigest()


@dataclass
class Budget:
    max_calls: int = 6
    max_seconds: float = 60.0
    calls: int = 0
    started: float = 0.0

    def start(self) -> None:
        self.calls, self.started = 0, time.monotonic()

    def remaining_s(self) -> float:
        return self.max_seconds - (time.monotonic() - self.started) if self.started else self.max_seconds

    def check_time(self) -> None:
        if self.started and time.monotonic() - self.started > self.max_seconds:
            raise BudgetExceeded(f"time budget of {self.max_seconds}s used")

    def spend(self) -> None:
        if self.calls >= self.max_calls:
            raise BudgetExceeded(f"tool-call budget of {self.max_calls} used")
        if self.started and time.monotonic() - self.started > self.max_seconds:
            raise BudgetExceeded(f"time budget of {self.max_seconds}s used")
        self.calls += 1


class ToolRegistry:
    def __init__(self, audit: AuditLog | None = None):
        self.tools: dict[str, Tool] = {}
        self.audit = audit

    def register(self, name: str, description: str):
        def deco(fn):
            # The word scan covers the name and the first sentence of the description,
            # so a description can still say what the tool does *not* do.
            if WRITE_WORDS.search(name) or WRITE_WORDS.search(description.split(".")[0]):
                raise ToolRefused(f"tool {name!r} looks like it can change something; refused")
            self.tools[name] = Tool(name, description, fn)
            return fn

        return deco

    def manifest(self) -> dict[str, str]:
        return {n: t.digest for n, t in sorted(self.tools.items())}

    def verify_manifest(self, path: str | Path) -> None:
        pinned = json.loads(Path(path).read_text())
        now = self.manifest()
        if pinned != now:
            added = set(now) - set(pinned)
            removed = set(pinned) - set(now)
            changed = {n for n in set(now) & set(pinned) if now[n] != pinned[n]}
            raise ToolRefused(f"tool manifest changed: added={added} removed={removed} changed={changed}")

    def write_manifest(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.manifest(), indent=2) + "\n")

    def call(self, name: str, budget: Budget, case_id: str, **kwargs: Any) -> Any:
        if name not in self.tools:
            raise ToolRefused(f"unknown tool {name!r}")
        budget.spend()
        if self.audit:
            self.audit.append("agent", "tool_call", case=case_id, tool=name, args=kwargs)
        return self.tools[name].fn(**kwargs)
