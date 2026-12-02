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
    kind: str                 # "detector" | "residual" | "command" | "history" | "kb"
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


def correlate(cases: list[Case], window_s: float = 600.0) -> list[Case]:
    """Merge cases of the same machine that start within ``window_s`` of each other."""
    out: list[Case] = []
    for c in sorted(cases, key=lambda c: (c.machine, c.start_s)):
        if out and out[-1].machine == c.machine and c.start_s - out[-1].end_s <= window_s:
            last = out[-1]
            last.end_s = max(last.end_s, c.end_s)
            last.score = max(last.score, c.score)
            last.evidence.extend(e for e in c.evidence if e.id not in last.evidence_ids())
        else:
            out.append(c)
    return out
