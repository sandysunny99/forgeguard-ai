"""Lab clients that write setpoints: the legitimate HMI and the attack injector.

Both refuse non-lab targets (netguard) before connecting. Every write is printed with a
timestamp so the ground-truth label file matches what happened on the wire.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time

from asyncua import Client

from forgeguard_lab.netguard import require_lab_target
from forgeguard_lab.server import NS_URI


async def _node(client: Client, machine: str, var: str):
    idx = await client.get_namespace_index(NS_URI)
    return await client.nodes.objects.get_child([f"{idx}:{machine}", f"{idx}:{var}"])


async def lab_write(url: str, machine: str, var: str, value: float, actor: str) -> dict:
    require_lab_target(url)
    async with Client(url=url) as client:
        node = await _node(client, machine, var)
        await node.write_value(float(value))
    rec = {"t": time.time(), "actor": actor, "machine": machine, "node": var, "value": value}
    print(json.dumps(rec), flush=True)
    return rec


async def hmi_recipe(url: str, machine: str, levels: list[float], every_s: float, rounds: int):
    """Legitimate recipe changes on a fixed schedule (the 'approved' writes)."""
    for i in range(rounds):
        await lab_write(url, machine, "Setpoint", levels[i % len(levels)], actor="hmi")
        await asyncio.sleep(every_s)


async def attack(url: str, machine: str, level: str, value: float, steps: int = 10, dt: float = 1.0):
    """Lab-only attack. naive/insider: one write; stealthy: small steps plus spoofed reports."""
    if level in ("naive", "insider"):
        return [await lab_write(url, machine, "Setpoint", value, actor=f"attacker:{level}")]
    recs = []
    require_lab_target(url)
    async with Client(url=url) as client:
        sp = await _node(client, machine, "Setpoint")
        start = await sp.read_value()
    for k in range(1, steps + 1):
        v = start + (value - start) * k / steps
        recs.append(await lab_write(url, machine, "Setpoint", v, actor="attacker:stealthy"))
        await asyncio.sleep(dt)
    return recs


def main() -> None:
    ap = argparse.ArgumentParser(description="Lab-only setpoint writer (HMI or attacker)")
    ap.add_argument("role", choices=["hmi", "attack"])
    ap.add_argument("--url", default="opc.tcp://replay:4840/forgeguard/")
    ap.add_argument("--machine", default="gun_E01")
    ap.add_argument("--level", default="insider", choices=["naive", "insider", "stealthy"])
    ap.add_argument("--value", type=float, default=4.6)
    a = ap.parse_args()
    if a.role == "hmi":
        asyncio.run(hmi_recipe(a.url, a.machine, [4.0, 4.5, 5.0], 600, 1000))
    else:
        asyncio.run(attack(a.url, a.machine, a.level, a.value))


if __name__ == "__main__":
    main()
