import json

from forgeguard.watchdog.audit import AuditLog, verify
from forgeguard.watchdog.guard import Heartbeat, KillSwitch


def _log(tmp_path, n=5):
    log = AuditLog(tmp_path / "audit.jsonl")
    for i in range(n):
        log.append("test", "event", i=i)
    return log


def test_intact_chain_verifies(tmp_path):
    log = _log(tmp_path)
    assert verify(log.path) is None


def test_edit_is_detected(tmp_path):  # failure control: tampering must break the chain
    log = _log(tmp_path)
    lines = log.path.read_text().splitlines()
    rec = json.loads(lines[2])
    rec["data"]["i"] = 99
    lines[2] = json.dumps(rec, sort_keys=True)
    log.path.write_text("\n".join(lines) + "\n")
    assert verify(log.path) == 2


def test_deleted_line_is_detected(tmp_path):
    log = _log(tmp_path)
    lines = log.path.read_text().splitlines()
    del lines[1]
    log.path.write_text("\n".join(lines) + "\n")
    assert verify(log.path) == 1


def test_reopen_continues_chain(tmp_path):
    _log(tmp_path, 3)
    log2 = AuditLog(tmp_path / "audit.jsonl")
    log2.append("test", "after_restart")
    assert verify(log2.path) is None


def test_kill_switch_is_logged(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl")
    ks = KillSwitch(tmp_path / "STOP_AGENTS", log)
    ks.stop_agents("operator", "test")
    assert ks.agents_stopped
    ks.resume_agents("operator", "done")
    assert not ks.agents_stopped
    events = [json.loads(x)["event"] for x in log.path.read_text().splitlines()]
    assert events == ["kill_switch_on", "kill_switch_off"]


def test_heartbeat_stale():
    hb = Heartbeat(timeout_s=10)
    hb.beat("detector", now=0)
    hb.beat("agents", now=15)
    assert hb.stale(now=20) == ["detector"]
