"""Heartbeat and kill switch for ForgeGuard's own components.

The kill switch stops the *agents* only. Detection, triage and the fixed pipeline keep
running, so turning off the AI never blinds the plant monitor. Every switch is logged.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from forgeguard.watchdog.audit import AuditLog


@dataclass
class Heartbeat:
    timeout_s: float = 30.0
    last_seen: dict[str, float] = field(default_factory=dict)

    def beat(self, component: str, now: float | None = None) -> None:
        self.last_seen[component] = time.time() if now is None else now

    def stale(self, now: float | None = None) -> list[str]:
        t = time.time() if now is None else now
        return sorted(c for c, s in self.last_seen.items() if t - s > self.timeout_s)


class KillSwitch:
    """File-backed switch, so an operator can flip it with `touch` even if the app hangs."""

    def __init__(self, flag_file: str | Path, audit: AuditLog):
        self.flag = Path(flag_file)
        self.audit = audit

    @property
    def agents_stopped(self) -> bool:
        return self.flag.exists()

    def stop_agents(self, who: str, reason: str) -> None:
        self.flag.parent.mkdir(parents=True, exist_ok=True)
        self.flag.write_text(reason)
        self.audit.append(who, "kill_switch_on", reason=reason)

    def resume_agents(self, who: str, reason: str) -> None:
        if self.flag.exists():
            self.flag.unlink()
        self.audit.append(who, "kill_switch_off", reason=reason)
