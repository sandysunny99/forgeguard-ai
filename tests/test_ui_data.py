"""Dashboard data layer and a headless run of the dashboard on simulated demo cases.

Failure controls: an unknown citation must be marked "unknown"; a refused proposal must show as
"refused", not as a tool call; a half-written last line must not break loading.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from forgeguard.ui.data import audit_events, case_table, counts, latest_by_case, read_jsonl, resolve_citations, timeline

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    out = tmp_path_factory.mktemp("demo")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "demo_cases.py"), "--out", str(out)], check=True,
                   capture_output=True)
    return out


def test_demo_cases_cover_every_route(demo):
    t = case_table(read_jsonl(demo / "cases.jsonl"))
    assert set(t["route"]) == {"security_analyst", "maintenance_technician", "both_teams", "hold_for_review"}
    c = counts(t)
    assert c["cases"] == 6 and c["held"] == 2


def test_half_written_line_and_old_rows_load(tmp_path):
    old = {"case": {"case_id": "gun_E01-1", "machine": "gun_E01", "tier": "R2", "decision": "attack",
                    "p_attack": 0.9, "risk": 1.0, "evidence": []},
           "gate": {"passed": True, "route": "security_analyst", "label": "attack", "reasons": []}}
    f = tmp_path / "cases.jsonl"
    f.write_text(json.dumps(old) + "\n" + json.dumps(old) + "\n" + '{"case": {"case_')
    rows = read_jsonl(f)
    assert len(rows) == 2
    t = case_table(rows)
    assert len(t) == 1 and t["updates"].iloc[0] == 1 and t["mode"].iloc[0] == "pipeline"
    assert timeline(rows[0])[0]["agent"] == "fixed pipeline"


def test_timeline_orders_agents_and_marks_refusals(demo):
    latest = latest_by_case(read_jsonl(demo / "cases.jsonl"))
    replan = latest["gun_E03-1796001200"]["row"]
    agents = [s["agent"] for s in timeline(replan)]
    assert agents[0] == "coordinator" and agents[-1] == "reporter"
    assert agents.index("security") > agents.index("maintenance")       # the re-planned investigator runs second
    model = latest["cnc_M02-1796003000"]["row"]
    steps = timeline(model)
    assert [s["step"] for s in steps if s.get("tool") == "write_setpoint"] == ["refused"]


def test_citations_resolve_and_unknown_is_marked(demo):
    row = latest_by_case(read_jsonl(demo / "cases.jsonl"))["gun_E01-1796000000"]["row"]
    kinds = {c["kind"] for cl in resolve_citations(row) for c in cl["cites"]}
    assert "unknown" not in kinds and any(k.startswith("evidence") for k in kinds)
    row["report"]["claims"].append({"text": "made up", "cites": ["ev_000000000000"]})
    assert resolve_citations(row)[-1]["cites"][0]["kind"] == "unknown"


def test_audit_events_filter_by_case(demo):
    every = audit_events(demo / "audit" / "audit.jsonl")
    one = audit_events(demo / "audit" / "audit.jsonl", case_id="gun_E01-1796000000")
    assert len(one) and len(one) < len(every) and set(one["case"]) == {"gun_E01-1796000000"}
    assert "tool_call" in set(one["event"])


def test_dashboard_runs_headless_on_demo_cases(demo, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("FORGEGUARD_RESULTS", str(demo))
    monkeypatch.chdir(ROOT)
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=30).run()
    assert not at.exception
    assert any("Simulated demo cases" in w.value for w in at.warning)
    assert [m.value for m in at.metric][:1] == ["6"]
