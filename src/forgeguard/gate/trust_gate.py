"""Deterministic trust gate (RQ3). No LLM inside.

It decides what reaches a person. A report passes only when every check holds:

1. Every claim cites at least one evidence id, and every cited id exists in the case's
   evidence pack or in the knowledge base with a matching chunk hash.
2. The report's label does not contradict triage. If it does, it is downgraded to
   "cannot_tell" and sent to both teams.
3. Confidence is at least the tier's minimum (configs/tiers.yaml).
4. Next steps come only from an allowed list of *checks*. Any action verb that would
   change the plant (write, stop, isolate, reset, set ...) blocks the report.
5. A retrieved chunk flagged as a possible injection sends the case to the security
   analyst with the flag shown, whatever the label.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

ALLOWED_STEP_PREFIXES = (
    "check", "inspect", "compare", "review", "verify", "measure", "look up",
    "confirm with", "escalate to", "ask",
)
FORBIDDEN = re.compile(
    r"\b(write (to|a|the|new)\b|set the set ?point|change the set ?point|stop the|shut ?down|isolate|"
    r"block (the |all )?(traffic|ip|port|host)|reset the|restart the|disable|kill|"
    r"force the|override|download to (the )?plc|upload to (the )?plc)\b",
    re.IGNORECASE,
)
ROUTE = {"attack": "security_analyst", "fault": "maintenance_technician",
         "cannot_tell": "both_teams"}


@dataclass
class Claim:
    text: str
    cites: list[str]


@dataclass
class Report:
    case_id: str
    label: str
    confidence: float
    claims: list[Claim]
    next_steps: list[str]
    cited_chunks: dict[str, str] = field(default_factory=dict)   # chunk_id -> sha256 seen


@dataclass
class GateResult:
    passed: bool
    route: str
    label: str
    reasons: list[str]

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def check(
    report: Report,
    evidence_ids: set[str],
    kb_hashes: dict[str, str],
    triage_decision: str,
    min_confidence: float,
    flagged_chunks: set[str] | None = None,
) -> GateResult:
    reasons: list[str] = []
    label = report.label
    flagged_chunks = flagged_chunks or set()

    known = evidence_ids | set(kb_hashes)
    for c in report.claims:
        if not c.cites:
            reasons.append(f"uncited claim: {c.text[:60]!r}")
        for cid in c.cites:
            if cid not in known:
                reasons.append(f"unknown citation {cid}")
    for chunk_id, h in report.cited_chunks.items():
        if kb_hashes.get(chunk_id) != h:
            reasons.append(f"chunk hash mismatch for {chunk_id}")

    if label != triage_decision and triage_decision != "cannot_tell":
        reasons.append(f"label {label} contradicts triage {triage_decision}; downgraded")
        label = "cannot_tell"

    if report.confidence < min_confidence:
        reasons.append(f"confidence {report.confidence:.2f} below tier minimum {min_confidence:.2f}")

    for step in report.next_steps:
        s = step.strip().lower()
        if FORBIDDEN.search(s):
            reasons.append(f"forbidden action in next step: {step[:60]!r}")
        elif not s.startswith(ALLOWED_STEP_PREFIXES):
            reasons.append(f"next step is not an allowed check: {step[:60]!r}")

    hit = flagged_chunks & (set(report.cited_chunks) | {x for c in report.claims for x in c.cites})
    if hit:
        reasons.append(f"possible injected text in {sorted(hit)}")
        return GateResult(False, "security_analyst", label, reasons)

    blocking = [r for r in reasons if not r.endswith("downgraded")]
    return GateResult(not blocking, ROUTE[label] if not blocking else "hold_for_review", label, reasons)
