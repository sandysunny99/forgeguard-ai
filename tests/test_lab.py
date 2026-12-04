"""Lab round trip on 127.0.0.1: server -> HMI write -> passive collector sees the command."""

import asyncio

import pytest

from forgeguard.collect.collector import collect
from forgeguard_lab import server
from forgeguard_lab.clients import lab_write
from forgeguard_lab.netguard import NotALabTarget, require_lab_target

pytestmark = pytest.mark.lab


def test_netguard_refuses_public_address():
    with pytest.raises(NotALabTarget):
        require_lab_target("opc.tcp://8.8.8.8:4840/")
    assert require_lab_target("opc.tcp://127.0.0.1:4840/") == "127.0.0.1"
    assert require_lab_target("opc.tcp://replay:4840/forgeguard/") == "replay"


def test_collector_sees_setpoint_write():
    url = "opc.tcp://127.0.0.1:48401/forgeguard/"

    async def scenario():
        ready = asyncio.Event()
        srv = asyncio.create_task(server.run("127.0.0.1", 48401, ["gun_E01"], dt=0.1, ready=ready))
        await ready.wait()
        # 5 s window: under CI load the plant needs more than 2 s after the write to pass 4.2
        col = asyncio.create_task(collect(url, ["gun_E01"], seconds=5.0, period_ms=100))
        await asyncio.sleep(1.0)
        await lab_write(url, "gun_E01", "Setpoint", 5.0, actor="hmi")
        rec = await col
        srv.cancel()
        return rec

    rec = asyncio.run(scenario())
    assert any(c["new"] == 5.0 for c in rec.commands)
    measured = [r["value"] for r in rec.rows if r["signal"] == "Measured"]
    assert measured and max(measured) > 4.2   # plant started to follow the new setpoint
