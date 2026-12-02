"""Passive collector: subscribe to OPC UA data changes and record them. Read only.

It never calls a write method. ``tests/test_read_only.py`` fails the build if any module
in ``forgeguard`` gains one. Setpoint changes are recorded as command events, so the
command-vs-physics check can see "the command moved first".

Modbus: poll holding registers with read-only function codes (3/4) once the lab's Modbus
mirror exists. Network-level write sources (which IP wrote) come from Zeek + the CISA
ICSNPP parsers in the full profile.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from asyncua import Client

NS_URI = "urn:forgeguard:lab"


@dataclass
class Recorder:
    rows: list[dict] = field(default_factory=list)
    commands: list[dict] = field(default_factory=list)
    _last: dict[str, float] = field(default_factory=dict)

    def datachange_notification(self, node, val, data):  # asyncua callback name
        key = self.keys.get(node.nodeid.to_string(), "?:?")
        machine, signal = key.split(":")
        t = time.time()
        self.rows.append({"machine": machine, "signal": signal, "t_s": t, "value": float(val)})
        if signal == "Setpoint":
            old = self._last.get(key)
            if old is not None and old != val:
                self.commands.append({"machine": machine, "t_s": t, "node": signal,
                                      "old": old, "new": float(val), "source": "unknown"})
            self._last[key] = float(val)

    keys: dict[str, str] = field(default_factory=dict)


async def collect(url: str, machines: list[str], seconds: float, period_ms: int = 500) -> Recorder:
    rec = Recorder()
    async with Client(url=url) as client:
        idx = await client.get_namespace_index(NS_URI)
        nodes = []
        for m in machines:
            for sig in ("Setpoint", "Measured"):
                n = await client.nodes.objects.get_child([f"{idx}:{m}", f"{idx}:{sig}"])
                rec.keys[n.nodeid.to_string()] = f"{m}:{sig}"
                nodes.append(n)
        sub = await client.create_subscription(period_ms, rec)
        await sub.subscribe_data_change(nodes)
        await asyncio.sleep(seconds)
        await sub.delete()
    return rec
