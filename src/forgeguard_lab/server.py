"""OPC UA replay server: one object per machine with Setpoint and Measured variables.

Each tick the server reads the current Setpoint node (which the HMI or the injector may
have changed), steps a first-order plant model, and publishes Measured. A physical fault
can be scheduled on the server side, because faults happen in the machine, not on the
network.

Modbus TCP: pymodbus 3.16 moved to a new SimDevice API; a Modbus mirror of these values is
a TODO for week 2 (see docs/SETUP.md). The collector already reads both.

Run inside the lab only:  python -m forgeguard_lab.server --host 0.0.0.0 --port 4840
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import math

from asyncua import Server, ua

NS_URI = "urn:forgeguard:lab"
log = logging.getLogger("forgeguard_lab.server")


class Machine:
    def __init__(self, name: str, setpoint: float = 4.0, tau_s: float = 8.0, noise: float = 0.02):
        self.name, self.tau_s, self.noise = name, tau_s, noise
        self.measured = setpoint
        self.initial_setpoint = setpoint
        self.fault: str | None = None
        self.fault_age = 0

    def step(self, setpoint: float, dt: float, rng_normal) -> float:
        a = math.exp(-dt / (self.tau_s * (4 if self.fault == "sluggish" else 1)))
        self.measured = a * self.measured + (1 - a) * setpoint + rng_normal() * self.noise
        out = self.measured
        if self.fault == "drift":
            self.fault_age += 1
            out += 0.002 * self.fault_age
        return out


async def build(host: str, port: int, machines: list[str]):
    server = Server()
    await server.init()
    server.set_endpoint(f"opc.tcp://{host}:{port}/forgeguard/")
    server.set_server_name("ForgeGuard replay lab")
    idx = await server.register_namespace(NS_URI)
    nodes = {}
    for name in machines:
        obj = await server.nodes.objects.add_object(idx, name)
        sp = await obj.add_variable(idx, "Setpoint", 4.0, varianttype=ua.VariantType.Double)
        me = await obj.add_variable(idx, "Measured", 4.0, varianttype=ua.VariantType.Double)
        await sp.set_writable()          # the lab HMI and the injector write here
        await me.set_writable()          # lets the stealthy injector spoof reports (lab only)
        nodes[name] = (sp, me, Machine(name))
    return server, nodes


async def run(host: str, port: int, machines: list[str], dt: float, ticks: int | None = None,
              ready: asyncio.Event | None = None):
    import random

    rnd = random.Random(0)
    server, nodes = await build(host, port, machines)
    async with server:
        if ready:
            ready.set()
        n = 0
        while ticks is None or n < ticks:
            for sp, me, mach in nodes.values():
                s = await sp.read_value()
                await me.write_value(mach.step(s, dt, lambda: rnd.gauss(0, 1)))
            n += 1
            await asyncio.sleep(dt)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=4840)
    ap.add_argument("--machines", default="gun_E01,gun_E02,gun_E03")
    ap.add_argument("--dt", type=float, default=1.0)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run(a.host, a.port, a.machines.split(","), a.dt))


if __name__ == "__main__":
    main()
