"""ForgeGuard command line.

  forgeguard watch --config light     passive lab watch: collect -> detect -> triage -> gate
  forgeguard verify-audit             check the hash chain of the audit log
  forgeguard kb-ingest FILE...        add text/markdown files to the local knowledge index
  forgeguard stop-agents / resume-agents
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd
import typer

from forgeguard.agents.default_tools import Stores, default_registry
from forgeguard.agents.graph import investigate
from forgeguard.agents.team import LOOKBACK_S
from forgeguard.agents.tools import Budget
from forgeguard.cases.builder import Case, CaseTracker, Evidence
from forgeguard.config import CONFIG_DIR, load_config, load_tiers, tier_of
from forgeguard.detect.residuals import LagModel, attribution_features, rule_attribution
from forgeguard.gate.trust_gate import check
from forgeguard.knowledge.store import KnowledgeBase, chunk_text
from forgeguard.triage.triage import CostRule
from forgeguard.watchdog.audit import AuditLog, verify
from forgeguard.watchdog.guard import KillSwitch

app = typer.Typer(add_completion=False, help=__doc__)


def _audit(cfg) -> AuditLog:
    return AuditLog(cfg["paths"]["audit_log"])


@app.command("verify-audit")
def verify_audit(config: str = "light") -> None:
    bad = verify(load_config(config)["paths"]["audit_log"])
    typer.echo("audit chain intact" if bad is None else f"audit chain broken at record {bad}")
    raise typer.Exit(0 if bad is None else 1)


@app.command("kb-ingest")
def kb_ingest(files: list[Path], config: str = "light") -> None:
    """Index local text files. Manuals stay on this machine; never commit data/index."""
    cfg = load_config(config)
    idx = Path(cfg["paths"]["knowledge_index"]) / "chunks.jsonl"
    kb = KnowledgeBase.load(idx) if idx.exists() else KnowledgeBase()
    for f in files:
        pages = f.read_text(errors="ignore").split("\f")      # form feed = page break
        kb.add(chunk_text(str(f), pages))
    kb.save(idx)
    flagged = kb.injection_flags()
    _audit(cfg).append("cli", "kb_ingest", files=[str(f) for f in files], chunks=len(kb.chunks),
                       flagged=sorted(flagged))
    typer.echo(f"{len(kb.chunks)} chunks; {len(flagged)} flagged as possible injected text")


@app.command("stop-agents")
def stop_agents(reason: str = "operator", config: str = "light") -> None:
    cfg = load_config(config)
    KillSwitch(Path(cfg["paths"]["results"]) / "STOP_AGENTS", _audit(cfg)).stop_agents("cli", reason)


@app.command("resume-agents")
def resume_agents(reason: str = "operator", config: str = "light") -> None:
    cfg = load_config(config)
    KillSwitch(Path(cfg["paths"]["results"]) / "STOP_AGENTS", _audit(cfg)).resume_agents("cli", reason)


def _frame(rows: list[dict], machine: str) -> pd.DataFrame:
    df = pd.DataFrame([r for r in rows if r["machine"] == machine])
    if df.empty:
        return df
    wide = df.pivot_table(index="t_s", columns="signal", values="value", aggfunc="last").sort_index()
    wide.index = pd.to_datetime(wide.index, unit="s")
    return wide.resample("1s").last().ffill().dropna()


@app.command()
def watch(config: str = "light", warmup_s: float = 120, window_s: float = 30,
          rounds: int = 0, endpoint: str = "") -> None:
    """Passive watch of the replay lab. rounds=0 runs until stopped."""
    from forgeguard.collect.collector import collect

    cfg = load_config(config)
    lab = cfg["lab"]
    if endpoint:
        lab["opcua_endpoint"] = endpoint
    audit = _audit(cfg)
    tiers = load_tiers()["tiers"]
    kill = KillSwitch(Path(cfg["paths"]["results"]) / "STOP_AGENTS", audit)
    idx = Path(cfg["paths"]["knowledge_index"]) / "chunks.jsonl"
    kb = KnowledgeBase.load(idx) if idx.exists() else KnowledgeBase()
    stores = Stores(kb=kb, devices={m: {"machine": m, "tier": tier_of(m),
                                        "approved_setpoints": sorted(lab.get("approved_setpoints", []))}
                                    for m in lab["machines"]})
    registry = default_registry(stores, audit)
    registry.verify_manifest(CONFIG_DIR / "tool_manifest.json")
    approved = set(lab.get("approved_setpoints", []))
    out = Path(cfg["paths"]["results"]) / "cases.jsonl"
    audit.append("forgeguard", "watch_start", config=config, machines=lab["machines"])

    rec = asyncio.run(collect(lab["opcua_endpoint"], lab["machines"], warmup_s))
    models = {}
    for m in lab["machines"]:
        f = _frame(rec.rows, m)
        if len(f) >= 10:
            models[m] = (LagModel.fit(f["Setpoint"].to_numpy(), f["Measured"].to_numpy()),
                         (f["Setpoint"].min(), f["Setpoint"].max()))
    audit.append("forgeguard", "models_fitted", machines=sorted(models))

    tracker = CaseTracker(cfg["budget"]["merge_gap_s"])   # one incident = one case across windows
    n = 0
    while rounds == 0 or n < rounds:
        n += 1
        rec = asyncio.run(collect(lab["opcua_endpoint"], lab["machines"], window_s))
        # What the agents' read-only tools see: the last 30 min, so a case merged across windows
        # is read over its whole span, not only the current window.
        ts = pd.DataFrame(rec.rows)
        ts = ts if stores.timeseries.empty else pd.concat([stores.timeseries, ts])
        stores.timeseries = ts[ts["t_s"] >= ts["t_s"].max() - LOOKBACK_S] if not ts.empty else ts
        new_cmds = pd.DataFrame(rec.commands)
        stores.commands = (new_cmds if stores.commands.empty else pd.concat([stores.commands, new_cmds])).tail(10000)
        for m, (model, _rng) in models.items():
            f = _frame(rec.rows, m)
            if len(f) < 5:
                continue
            t = (f.index - f.index[0]).total_seconds().to_numpy()
            cmds = [c for c in rec.commands if c["machine"] == m]
            ok_idx = [int(np.argmin(np.abs(f.index.astype("int64") / 1e9 - c["t_s"])))
                      for c in cmds if c["new"] in approved]
            feats = attribution_features(model, f["Setpoint"].to_numpy(), f["Measured"].to_numpy(),
                                         t, min_step=1e-3, approved_idx=ok_idx,
                                         normal_range=(min(approved, default=-np.inf),
                                                       max(approved, default=np.inf)))
            verdict = rule_attribution(feats, z_alarm=4.0)
            if (verdict == "normal").all():
                continue
            label = "attack" if "attack" in verdict else "fault"
            tier = tier_of(m)
            p_attack = 0.9 if label == "attack" else 0.05   # rule baseline; triage model replaces this
            ev = [Evidence("residual", f"max residual z {feats['resid_abs_z'].max():.1f}",
                           {"max_z": float(feats["resid_abs_z"].max())})]
            ev += [Evidence("command", f"setpoint {c['old']} -> {c['new']}", c) for c in cmds]
            case, is_new = tracker.add(Case(m, tier, float(f.index[0].timestamp()), float(f.index[-1].timestamp()),
                                            float(feats["resid_abs_z"].max()), p_attack, "cannot_tell", ev), window=n)
            decision = CostRule(tiers[tier]["cost_ratio"], cfg["triage"]["review_cost"]).decide(case.p_attack)
            case.decision = decision
            inv = investigate(case, registry, Budget(cfg["agents"]["max_tool_calls"], cfg["agents"]["max_seconds"]),
                              cfg["agents"]["llm"], lambda: kill.agents_stopped, cfg["agents"].get("mode", "team"),
                              cfg["agents"]["max_replans"])
            gate = check(inv.report, case.evidence_ids(), kb.hashes(), decision,
                         tiers[tier]["gate_min_confidence"], kb.injection_flags())
            row = {"case": case.to_dict(), "gate": gate.to_dict(), "new_case": is_new,
                   "investigation": inv.summary(), "report": asdict(inv.report)}
            with out.open("a") as fh:
                fh.write(json.dumps(row, default=str) + "\n")
            audit.append("forgeguard", "case" if is_new else "case_update", case=case.case_id,
                         decision=decision, route=gate.route, passed=gate.passed,
                         mode=inv.mode, tool_calls=inv.tool_calls, stop_reason=inv.stop_reason)
            typer.echo(f"{case.case_id}{'' if is_new else ' (updated)'}: {decision} -> {gate.route}")
        for closed in tracker.expire(time.time(), window=n):
            audit.append("forgeguard", "case_closed", case=closed.case_id, decision=closed.decision)


if __name__ == "__main__":
    app()
