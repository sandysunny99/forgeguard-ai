"""Case builder: turn alarm points into cases with an evidence pack.

enrich -> score -> risk = score x tier weight x confidence -> correlate per device within
10 minutes -> evidence pack. Every evidence item has an id that the agents and the trust
gate must cite.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any

TIER_WEIGHT = {"R0": 0.25, "R1": 0.5, "R2": 0.75, "R3": 1.0}


@dataclass
class Evidence:
    kind: str                 # "detector" | "residual" | "command" | "history" | "kb" | "tool"
    summary: str
    values: dict[str, Any] = field(default_factory=dict)
    id: str = ""

    def __post_init__(self):
        if not self.id:
            raw = json.dumps([self.kind, self.summary, self.values], sort_keys=True, default=str)
            self.id = "ev_" + hashlib.sha256(raw.encode()).hexdigest()[:12]


@dataclass
class Case:
    machine: str
    tier: str
    start_s: float
    end_s: float
    score: float
    p_attack: float = 0.5
    decision: str = "cannot_tell"
    evidence: list[Evidence] = field(default_factory=list)

    @property
    def case_id(self) -> str:
        return f"{self.machine}-{int(self.start_s)}"

    @property
    def confidence(self) -> float:
        return abs(self.p_attack - 0.5) * 2

    @property
    def risk(self) -> float:
        return self.score * TIER_WEIGHT.get(self.tier, 0.5) * max(self.confidence, 0.1)

    def evidence_ids(self) -> set[str]:
        return {e.id for e in self.evidence}

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.update(case_id=self.case_id, risk=self.risk, confidence=self.confidence)
        return d


def merge_into(a: Case, b: Case) -> Case:
    """Merge case ``b`` into ``a`` (same machine): widen the time span, keep the highest score,
    add new evidence, and keep the highest attack probability. A later window that looks like a
    fault (a gun still settling after a write) must not overturn an attack: calling an attack a
    fault costs 5-50x more than the reverse (configs/tiers.yaml cost_ratio)."""
    if a.machine != b.machine:
        raise ValueError(f"cannot merge cases of {a.machine} and {b.machine}")
    a.end_s = max(a.end_s, b.end_s)
    a.score = max(a.score, b.score)
    a.p_attack = max(a.p_attack, b.p_attack)
    known = a.evidence_ids()
    a.evidence.extend(e for e in b.evidence if e.id not in known)
    return a


def correlate(cases: list[Case], window_s: float = 600.0) -> list[Case]:
    """Merge cases of the same machine that start within ``window_s`` of the previous one's end."""
    out: list[Case] = []
    for c in sorted(cases, key=lambda c: (c.machine, c.start_s)):
        if out and out[-1].machine == c.machine and c.start_s - out[-1].end_s <= window_s:
            merge_into(out[-1], c)
        else:
            out.append(c)
    return out


class CaseTracker:
    """Open cases per machine across watch windows.

    ``add`` merges a new window's case into the machine's open case (same case id, so the case
    is updated, not duplicated) when it starts within ``gap_s`` of that case's end, or when the
    machine also alarmed in the previous window (so a slow investigation between windows cannot
    split one incident). Otherwise the open case is closed and a new case opens. ``expire``
    returns every case closed since the last call: replaced ones, and ones not extended in the
    previous or current window and idle for more than ``gap_s``."""

    def __init__(self, gap_s: float):
        self.gap_s = gap_s
        self.open: dict[str, Case] = {}
        self.last_window: dict[str, int] = {}
        self._closed: list[Case] = []

    def add(self, case: Case, window: int | None = None) -> tuple[Case, bool]:
        cur = self.open.get(case.machine)
        adjacent = window is not None and self.last_window.get(case.machine, -10) >= window - 1
        if window is not None:
            self.last_window[case.machine] = window
        if cur is not None and (case.start_s - cur.end_s <= self.gap_s or adjacent):
            return merge_into(cur, case), False
        if cur is not None:
            self._closed.append(cur)
        self.open[case.machine] = case
        return case, True

    def expire(self, now_s: float, window: int | None = None) -> list[Case]:
        for m, c in list(self.open.items()):
            recent = window is not None and self.last_window.get(m, -10) >= window - 1
            if not recent and now_s - c.end_s > self.gap_s:
                self._closed.append(self.open.pop(m))
        closed, self._closed = self._closed, []
        return closed
