"""ForgeGuard dashboard (Streamlit). Read-only view of cases, gate results and the audit chain.

  streamlit run dashboard/app.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from forgeguard.config import load_config
from forgeguard.watchdog.audit import verify

cfg = load_config("light")
results = Path(cfg["paths"]["results"])
st.set_page_config(page_title="ForgeGuard", layout="wide")
st.title("ForgeGuard: attack or fault?")

audit_path = Path(cfg["paths"]["audit_log"])
bad = verify(audit_path)
st.caption("Audit chain intact" if bad is None else f"Audit chain BROKEN at record {bad}")
if (results / "STOP_AGENTS").exists():
    st.warning("Agents are stopped by the kill switch. Detection and the fixed pipeline still run.")

cases_file = results / "cases.jsonl"
if not cases_file.exists():
    st.info("No cases yet. Start the lab with `docker compose up`.")
    st.stop()

rows = [json.loads(x) for x in cases_file.read_text().splitlines() if x]
table = pd.DataFrame([{
    "case": r["case"]["case_id"], "machine": r["case"]["machine"], "tier": r["case"]["tier"],
    "decision": r["case"]["decision"], "risk": round(r["case"]["risk"], 2),
    "route": r["gate"]["route"], "gate passed": r["gate"]["passed"],
} for r in rows])
c1, c2, c3 = st.columns(3)
c1.metric("Cases", len(table))
c2.metric("To security", int((table["route"] == "security_analyst").sum()))
c3.metric("To maintenance", int((table["route"] == "maintenance_technician").sum()))
st.dataframe(table, use_container_width=True, hide_index=True)

pick = st.selectbox("Case", table["case"])
case = next(r for r in rows if r["case"]["case_id"] == pick)
st.subheader("Evidence")
for ev in case["case"]["evidence"]:
    st.write(f"`{ev['id']}` ({ev['kind']}): {ev['summary']}")
st.subheader("Trust gate")
st.json(case["gate"])
