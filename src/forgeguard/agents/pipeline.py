"""Fixed pipeline baseline (RQ5) and the shared report builder.

The fixed pipeline always runs the same queries in the same order, with no LLM. The
LangGraph agents (``graph.py``) are compared against it on success, tool calls and time.
Both produce a ``Report`` that must pass the trust gate.
"""

from __future__ import annotations

from forgeguard.agents.tools import Budget, ToolRegistry
from forgeguard.cases.builder import Case
from forgeguard.gate.trust_gate import Claim, Report

SECURITY_STEPS = [
    "Check the Modbus/OPC UA write log for this machine in the last 30 minutes",
    "Compare the setpoint change with the approved HMI recipe schedule",
    "Escalate to the OT security analyst if the write source is not the HMI",
]
MAINTENANCE_STEPS = [
    "Inspect the part named in the cited manual page",
    "Compare measured value with setpoint over the last shift",
    "Review the maintenance history for the same fault code",
]


def run_fixed(case: Case, registry: ToolRegistry, budget: Budget) -> Report:
    budget.start()
    claims: list[Claim] = []
    cited_chunks: dict[str, str] = {}

    for ev in case.evidence:
        claims.append(Claim(text=ev.summary, cites=[ev.id]))

    if "search_knowledge" in registry.tools:
        query = "setpoint changed attack" if case.decision == "attack" else "fault drift wear electrode"
        hits = registry.call("search_knowledge", budget, case.case_id, query=query, k=2)
        for chunk_id, sha, text in hits:
            claims.append(Claim(text=f"Reference: {text[:80]}", cites=[chunk_id]))
            cited_chunks[chunk_id] = sha

    steps = {"attack": SECURITY_STEPS, "fault": MAINTENANCE_STEPS}.get(
        case.decision, SECURITY_STEPS[:1] + MAINTENANCE_STEPS[:1]
    )
    return Report(
        case_id=case.case_id,
        label=case.decision,
        confidence=case.confidence,
        claims=claims,
        next_steps=list(steps),
        cited_chunks=cited_chunks,
    )
