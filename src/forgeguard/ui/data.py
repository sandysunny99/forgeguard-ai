"""Read-only data layer for the dashboard: case file, investigation timeline, audit log.

It only reads ``results/cases.jsonl`` and the audit log; it never writes, never calls a tool and
never talks to the plant. Kept free of Streamlit so it is tested in CI with the light profile.
Rows written before the agent team existed (no ``investigation`` field) still load.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd

ROUTE_LABEL = {"security_analyst": "Security analyst", "maintenance_technician": "Maintenance technician",
               "both_teams": "Both teams", "hold_for_review": "Held for review"}
DECISION_LABEL = {"attack": "Attack", "fault": "Fault", "cannot_tell": "Cannot tell"}


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        return []
    out = []
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue                    # a half-written last line while the watch is running
    return out


def latest_by_case(rows: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Each case's latest row plus how many times it was written (1 + updates)."""
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        cid = r["case"]["case_id"]
        prev = out.get(cid)
        out[cid] = {"row": r, "writes": (prev["writes"] if prev else 0) + 1}
    return out


def case_table(rows: Iterable[dict[str, Any]]) -> pd.DataFrame:
    cols = ["case", "machine", "tier", "decision", "p_attack", "risk", "route", "gate_passed",
            "label_after_gate", "updates", "mode", "tool_calls", "stop_reason"]
    recs = []
    for cid, item in latest_by_case(rows).items():
        r = item["row"]
        c, g, inv = r["case"], r["gate"], r.get("investigation") or {}
        recs.append({"case": cid, "machine": c["machine"], "tier": c["tier"], "decision": c["decision"],
                     "p_attack": round(float(c.get("p_attack", float("nan"))), 3),
                     "risk": round(float(c.get("risk", float("nan"))), 3), "route": g["route"],
                     "gate_passed": bool(g["passed"]), "label_after_gate": g.get("label", c["decision"]),
                     "updates": item["writes"] - 1, "mode": inv.get("mode", "pipeline"),
                     "tool_calls": inv.get("tool_calls"), "stop_reason": inv.get("stop_reason", "")})
    return pd.DataFrame(recs, columns=cols)


def counts(table: pd.DataFrame) -> dict[str, int]:
    if table.empty:
        return {"cases": 0, "security_analyst": 0, "maintenance_technician": 0, "both_teams": 0, "held": 0}
    r = table["route"]
    return {"cases": len(table), "security_analyst": int((r == "security_analyst").sum()),
            "maintenance_technician": int((r == "maintenance_technician").sum()),
            "both_teams": int((r == "both_teams").sum()), "held": int((~table["gate_passed"]).sum())}


def timeline(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Ordered steps of one investigation: plan, each investigator's tool calls and findings."""
    inv = row.get("investigation") or {}
    if not inv:
        return [{"step": "pipeline", "agent": "fixed pipeline", "detail": "no agent trace (older row)"}]
    steps = [{"step": "plan", "agent": "coordinator",
              "detail": " → ".join(inv.get("plan", [])) or "no investigator needed",
              "replans": inv.get("replans", 0)}]
    trace, findings = inv.get("trace", []), inv.get("findings", [])
    for role in inv.get("done", []):
        for t in trace:
            if t["agent"] == role:
                steps.append({"step": "refused" if t.get("error") and not t.get("charged") else "tool",
                              "agent": role, "tool": t["tool"], "args": t.get("args", {}),
                              "evidence_id": t.get("evidence_id", ""), "seconds": t.get("seconds", 0.0),
                              "error": t.get("error", "")})
        for f in findings:
            if f["agent"] == role:
                steps.append({"step": "finding", "agent": role, "detail": f["text"],
                              "supports": f.get("supports", "none"), "cites": f.get("cites", [])})
    steps.append({"step": "report", "agent": "reporter",
                  "detail": f"{inv.get('tool_calls', 0)} tool call(s), {inv.get('seconds', 0):.2f} s"
                            + (f"; stopped: {inv['stop_reason']}" if inv.get("stop_reason") else "")})
    return steps


def resolve_citations(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Each report claim with its citations marked evidence / retrieved chunk / unknown."""
    ev = {e["id"]: e for e in row["case"].get("evidence", [])}
    chunks = (row.get("report") or {}).get("cited_chunks", {})
    out = []
    for cl in (row.get("report") or {}).get("claims", []):
        cites = []
        for cid in cl.get("cites", []):
            if cid in ev:
                cites.append({"id": cid, "kind": f"evidence ({ev[cid]['kind']})", "summary": ev[cid]["summary"]})
            elif cid in chunks:
                cites.append({"id": cid, "kind": "retrieved chunk", "summary": f"sha256 {chunks[cid][:12]}…"})
            else:
                cites.append({"id": cid, "kind": "unknown", "summary": "not in the evidence pack or the index"})
        out.append({"text": cl.get("text", ""), "cites": cites})
    return out


def audit_events(path: str | Path, case_id: str | None = None, limit: int = 200) -> pd.DataFrame:
    rows = []
    for r in read_jsonl(path):
        data = r.get("data", {})
        if case_id and data.get("case") != case_id:
            continue
        rows.append({"time": pd.to_datetime(r.get("ts", 0), unit="s"), "actor": r.get("actor"),
                     "event": r.get("event"), "case": data.get("case", ""),
                     "detail": json.dumps({k: v for k, v in data.items() if k != "case"}, default=str)[:200],
                     "hash": str(r.get("hash", ""))[:12]})
    return pd.DataFrame(rows[-limit:], columns=["time", "actor", "event", "case", "detail", "hash"])
