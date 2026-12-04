"""ForgeGuard dashboard (Streamlit). A read-only view of cases, the agent team's work, the trust
gate and the audit chain. It only reads files under ``results/``; it has no buttons that change
anything (the kill switch is flipped from the command line, so it is logged with a reason).

  streamlit run dashboard/app.py            # http://127.0.0.1:8501
  python scripts/demo_cases.py --out /tmp/fg_demo && FORGEGUARD_RESULTS=/tmp/fg_demo streamlit run dashboard/app.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import streamlit as st

from forgeguard.config import load_config
from forgeguard.ui.data import (
    DECISION_LABEL,
    ROUTE_LABEL,
    audit_events,
    case_table,
    counts,
    latest_by_case,
    read_jsonl,
    resolve_citations,
    timeline,
)
from forgeguard.watchdog.audit import verify

COLOUR = {"attack": "red", "fault": "orange", "cannot_tell": "violet", "none": "gray"}
AGENT_TITLE = {"coordinator": "Coordinator", "security": "Security investigator",
               "maintenance": "Maintenance investigator", "reporter": "Reporter", "fixed pipeline": "Fixed pipeline"}
ROUTE_COLOUR = {"security_analyst": "red", "maintenance_technician": "orange", "both_teams": "violet",
                "hold_for_review": "gray"}

st.set_page_config(page_title="ForgeGuard", page_icon="🛡️", layout="wide")
cfg = load_config("light")
results = Path(os.environ.get("FORGEGUARD_RESULTS", cfg["paths"]["results"]))   # override for the demo files
audit_path = (results / "audit" / "audit.jsonl" if "FORGEGUARD_RESULTS" in os.environ
              else Path(cfg["paths"]["audit_log"]))
rows = read_jsonl(results / "cases.jsonl")
table = case_table(rows)
latest = latest_by_case(rows)

# ---------------------------------------------------------------- sidebar: system state
with st.sidebar:
    st.header("ForgeGuard")
    st.caption("Read-only watchdog: attack or fault?")
    bad = verify(audit_path) if audit_path.exists() else None
    if not audit_path.exists():
        st.info("No audit log yet")
    elif bad is None:
        st.success("Audit chain intact")
    else:
        st.error(f"Audit chain broken at record {bad}")
    if (results / "STOP_AGENTS").exists():
        st.warning("Agents stopped by the kill switch. Detection, triage and the fixed pipeline still run.")
        st.code("forgeguard resume-agents --reason '...'", language="bash")
    else:
        st.success("Agents running")
        st.caption("Stop them with `forgeguard stop-agents --reason '...'`")
    a = cfg["agents"]
    st.caption(f"Mode `{a.get('mode', 'team')}` · LLM `{a['llm']}` · budget {a['max_tool_calls']} calls / "
               f"{a['max_seconds']} s per case")
    st.divider()
    machines = sorted(table["machine"].unique()) if not table.empty else []
    pick_m = st.multiselect("Machine", machines)
    pick_r = st.multiselect("Route", list(ROUTE_LABEL), format_func=ROUTE_LABEL.get)
    if st.button("Refresh"):
        st.rerun()

st.title("Cases")
if any(r.get("demo") for r in rows):
    st.warning("Simulated demo cases (scripts/demo_cases.py), not lab or plant results.")
if table.empty:
    st.info("No cases yet. Start the lab (`docker compose up`) or run `forgeguard watch`.")
    st.stop()

view = table
if pick_m:
    view = view[view["machine"].isin(pick_m)]
if pick_r:
    view = view[view["route"].isin(pick_r)]

c = counts(view)
m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Cases", c["cases"])
m2.metric("To security", c["security_analyst"])
m3.metric("To maintenance", c["maintenance_technician"])
m4.metric("To both teams", c["both_teams"])
m5.metric("Held by the gate", c["held"])

tab_cases, tab_detail, tab_audit = st.tabs(["All cases", "Case detail", "Audit log"])

with tab_cases:
    shown = view.drop(columns=["mode", "stop_reason"]).assign(
        decision=view["decision"].map(lambda x: DECISION_LABEL.get(x, x)),
        route=view["route"].map(lambda x: ROUTE_LABEL.get(x, x)),
        label_after_gate=view["label_after_gate"].map(lambda x: DECISION_LABEL.get(x, x)))
    st.dataframe(
        shown, hide_index=True, width="stretch",
        column_config={
            "p_attack": st.column_config.ProgressColumn("p(attack)", min_value=0.0, max_value=1.0, format="%.2f"),
            "risk": st.column_config.NumberColumn("Risk", format="%.2f"),
            "route": st.column_config.TextColumn("Route"),
            "gate_passed": st.column_config.CheckboxColumn("Gate passed"),
            "label_after_gate": st.column_config.TextColumn("Label after gate"),
            "tool_calls": st.column_config.NumberColumn("Tool calls"),
            "updates": st.column_config.NumberColumn("Updates"),
        })
    st.caption("One row per case (latest write). A case is updated, not duplicated, while one incident lasts.")

with tab_detail:
    pick = st.selectbox("Case", list(view["case"]), index=0)
    row = latest[pick]["row"]
    case, gate, inv = row["case"], row["gate"], row.get("investigation") or {}

    d = case["decision"]
    rt = gate["route"]
    st.markdown(f"### {pick} &nbsp; :{COLOUR[d]}-background[{DECISION_LABEL.get(d, d)}] → "
                f":{ROUTE_COLOUR.get(rt, 'gray')}-background[{ROUTE_LABEL.get(rt, rt)}]")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Machine", case["machine"], help=f"tier {case['tier']}")
    k2.metric("p(attack)", f"{case['p_attack']:.2f}", help="from triage; the cost rule turns it into the decision")
    k3.metric("Confidence", f"{case['confidence']:.2f}")
    k4.metric("Updates", latest[pick]["writes"] - 1)

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Investigation")
        groups: list[tuple[str, list[dict]]] = []
        for step in timeline(row):                        # consecutive steps of one agent share a box
            if groups and groups[-1][0] == step["agent"]:
                groups[-1][1].append(step)
            else:
                groups.append((step["agent"], [step]))
        for agent, steps in groups:
            with st.container(border=True):
                st.markdown(f"**{AGENT_TITLE.get(agent, agent.capitalize())}**")
                for s in steps:
                    if s["step"] == "plan":
                        again = f" · re-planned {s['replans']}×" if s.get("replans") else ""
                        st.markdown(f"Plan: {s['detail']}{again}")
                    elif s["step"] in ("tool", "refused"):
                        args = ", ".join(f"{k}={v:.0f}" if isinstance(v, float) else f"{k}={v}"
                                         for k, v in s["args"].items())
                        if s["step"] == "refused":
                            st.markdown(f":red-badge[refused] `{s['tool']}` :gray[{s['error']}]")
                        else:
                            st.markdown(f":blue-badge[tool] `{s['tool']}`"
                                        + (f" → `{s['evidence_id']}`" if s["evidence_id"] else "")
                                        + (f" :red[{s['error']}]" if s["error"] else "")
                                        + f"  \n:gray[{args}]")
                    elif s["step"] == "finding":
                        sup = s["supports"]
                        st.markdown(f":{COLOUR.get(sup, 'gray')}-badge[{sup}] {s['detail']}"
                                    + (f"  \n:gray[cites {', '.join(s['cites'])}]" if s["cites"] else ""))
                    else:
                        st.markdown(s["detail"])
        if inv.get("refused"):
            with st.expander(f"Refused proposals ({len(inv['refused'])})"):
                for r in inv["refused"]:
                    st.write(f"- {r}")

    with right:
        st.subheader("Trust gate")
        if gate["passed"]:
            st.success(f"Passed → {ROUTE_LABEL.get(gate['route'], gate['route'])}")
        else:
            st.error(f"Not passed → {ROUTE_LABEL.get(gate['route'], gate['route'])}")
        if gate.get("label") != d:
            st.warning(f"Label changed by the gate: {d} → {gate.get('label')}")
        for r in gate.get("reasons", []):
            st.write(f"- {r}")
        rep = row.get("report") or {}
        if rep.get("next_steps"):
            st.subheader("Next checks")
            st.markdown("\n".join(f"{i}. {x}" for i, x in enumerate(rep["next_steps"], 1)))

    st.subheader("Report claims and what they cite")
    for cl in resolve_citations(row):
        with st.container(border=True):
            st.write(cl["text"])
            for ct in cl["cites"]:
                col = "red" if ct["kind"] == "unknown" else "gray"
                st.markdown(f":{col}[`{ct['id']}` · {ct['kind']} · {ct['summary']}]")
    with st.expander(f"Evidence pack ({len(case.get('evidence', []))} items)"):
        for ev in case.get("evidence", []):
            st.markdown(f"`{ev['id']}` **{ev['kind']}**: {ev['summary']}")
            if ev["kind"] == "tool":
                st.code(json.dumps(ev.get("values", {}).get("result"), indent=1, default=str)[:1500], language="json")

with tab_audit:
    only = st.toggle("Only events of the selected case", value=False)
    ev = audit_events(audit_path, case_id=pick if only else None)
    st.dataframe(ev.iloc[::-1], hide_index=True, width="stretch")
    st.caption("Every record holds the hash of the one before it; `forgeguard verify-audit` checks the chain.")
