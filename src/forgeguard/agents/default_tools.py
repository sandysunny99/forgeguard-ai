"""Default implementations of the eight read-only tools, over in-memory stores.

In the lab these read from DuckDB/Parquet written by the passive collector. Each function
only reads. Descriptions are pinned in ``configs/tool_manifest.json``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from forgeguard.agents.tools import ToolRegistry
from forgeguard.knowledge.store import KnowledgeBase
from forgeguard.watchdog.audit import AuditLog

# A few ATT&CK for ICS techniques used in the lab scenarios. Names as on attack.mitre.org;
# re-check against the current release before citing in the thesis.
ATTACK_ICS = {
    "T0836": "Modify Parameter",
    "T0855": "Unauthorized Command Message",
    "T0856": "Spoof Reporting Message",
    "T0831": "Manipulation of Control",
    "T0832": "Manipulation of View",
    "T0814": "Denial of Service",
}


@dataclass
class Stores:
    timeseries: pd.DataFrame = field(default_factory=pd.DataFrame)   # machine, t_s, signal, value
    commands: pd.DataFrame = field(default_factory=pd.DataFrame)     # machine, t_s, node, old, new, source
    devices: dict[str, dict[str, Any]] = field(default_factory=dict)
    sensors: dict[str, dict[str, Any]] = field(default_factory=dict)
    maintenance: pd.DataFrame = field(default_factory=pd.DataFrame)  # machine, date, code, note
    past_cases: list[dict[str, Any]] = field(default_factory=list)
    kb: KnowledgeBase = field(default_factory=KnowledgeBase)


def default_registry(stores: Stores, audit: AuditLog | None = None) -> ToolRegistry:
    reg = ToolRegistry(audit)

    @reg.register("query_timeseries", "Read one machine's signals between two times.")
    def query_timeseries(machine: str, start_s: float, end_s: float) -> list[dict]:
        ts = stores.timeseries
        if ts.empty:
            return []
        m = (ts["machine"] == machine) & ts["t_s"].between(start_s, end_s)
        return ts[m].head(5000).to_dict("records")

    @reg.register("get_modbus_writes", "List setpoint changes the passive collector saw for a machine.")
    def get_modbus_writes(machine: str, start_s: float, end_s: float) -> list[dict]:
        c = stores.commands
        if c.empty:
            return []
        return c[(c["machine"] == machine) & c["t_s"].between(start_s, end_s)].to_dict("records")

    @reg.register("get_device_card", "Read the asset card of a machine: model, tier, PLC, owner team.")
    def get_device_card(machine: str) -> dict:
        return stores.devices.get(machine, {})

    @reg.register("get_sensor_profile", "Read a sensor's normal range, rate and linked setpoint.")
    def get_sensor_profile(sensor: str) -> dict:
        return stores.sensors.get(sensor, {})

    @reg.register("get_maintenance_history", "Read past work orders for a machine.")
    def get_maintenance_history(machine: str, limit: int = 20) -> list[dict]:
        mh = stores.maintenance
        if mh.empty:
            return []
        return mh[mh["machine"] == machine].tail(limit).to_dict("records")

    @reg.register("search_knowledge", "Search manuals and advisories; returns chunk id, hash and text.")
    def search_knowledge(query: str, k: int = 5) -> list[tuple[str, str, str]]:
        return [(c.id, c.sha256, c.text) for c, _ in stores.kb.search(query, k)]

    @reg.register("get_attack_technique", "Look up an ATT&CK for ICS technique by id.")
    def get_attack_technique(technique_id: str) -> dict:
        if technique_id not in ATTACK_ICS:            # never echo free text back as evidence
            return {"id": None, "name": "unknown technique id"}
        return {"id": technique_id, "name": ATTACK_ICS[technique_id]}

    @reg.register("get_similar_cases", "Find earlier cases on the same machine with the same label.")
    def get_similar_cases(machine: str, label: str, limit: int = 5) -> list[dict]:
        hits = [c for c in stores.past_cases if c.get("machine") == machine and c.get("label") == label]
        return hits[-limit:]

    return reg
