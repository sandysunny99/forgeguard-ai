"""The investigating team (phase 2, RQ5): coordinator -> security / maintenance -> reporter.

* **Coordinator** (no tools): plans which investigators run from the triage decision, and
  re-plans (at most ``max_replans`` times; with two investigators that is at most once) when
  a lone investigator finds nothing for its side.
* **Security investigator** and **maintenance investigator**: each sees only its own subset of
  the read-only tools (``ROLE_TOOLS``), only for the case's machine, through a ``Toolbox`` that
  counts every call against one shared case budget and checks the kill switch first.
  A *policy* decides which tools to call: ``RulePolicy`` (no LLM, adaptive rules) or
  ``forgeguard.agents.llm.LLMPolicy`` (a local model proposing JSON tool calls).
* **Reporter** (no tools, no LLM): turns findings into a ``Report`` for the trust gate. It may
  move a label towards "attack" but never towards "fault" (calling an attack a fault costs
  5-50x more than the reverse, configs/tiers.yaml). Every chunk the team retrieved goes to the
  gate, cited or not, so an injected chunk cannot hide by not being cited.

Limits (stated for RQ3): the gate checks that a citation exists, not that the finding's text is
faithful to it. LLM-written findings are marked "[model]" and screened for plant actions.

Every tool result becomes an ``Evidence`` item (kind "tool") in the case's evidence pack, so a
finding can cite it and the gate can check the citation. Retrieved chunks are cited by chunk id
and hash. Nothing here writes to the plant: the tools are queries and the output is a report.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from forgeguard.agents.pipeline import MAINTENANCE_STEPS, SECURITY_STEPS
from forgeguard.agents.tools import Budget, BudgetExceeded, ToolRefused, ToolRegistry
from forgeguard.cases.builder import Case, Evidence
from forgeguard.gate.trust_gate import Claim, Report

ROLE_TOOLS: dict[str, tuple[str, ...]] = {
    "security": ("get_modbus_writes", "get_device_card", "get_attack_technique",
                 "search_knowledge", "get_similar_cases", "query_timeseries"),
    "maintenance": ("query_timeseries", "get_maintenance_history", "get_sensor_profile",
                    "search_knowledge", "get_similar_cases", "get_device_card"),
}
INVESTIGATORS = tuple(ROLE_TOOLS)
SUPPORTS = ("attack", "fault", "none")
LOOKBACK_S = 1800.0          # writes up to 30 min before the case count
SLACK_S = 60.0               # tools may read up to 1 min after the case's end
MAX_K = {"k": 10, "limit": 50}
RESERVE_PER_ROLE = 2         # calls kept back for each investigator still to run


class AgentsStopped(Exception):
    """The kill switch was set while the team was working."""


@dataclass
class Finding:
    agent: str
    text: str
    cites: list[str]
    supports: str = "none"   # "attack" | "fault" | "none"


@dataclass
class ToolCallRecord:
    agent: str
    tool: str
    args: dict[str, Any]
    evidence_id: str = ""
    seconds: float = 0.0
    error: str = ""
    charged: bool = False     # counted against the budget (the tool ran, even if it then failed)


@dataclass
class Investigation:
    case: Case
    mode: str = "team"                       # "team" | "pipeline"
    plan: list[str] = field(default_factory=list)
    done: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    trace: list[ToolCallRecord] = field(default_factory=list)
    chunks: dict[str, str] = field(default_factory=dict)      # chunk id -> sha256 as retrieved
    refused: list[str] = field(default_factory=list)          # proposals the toolbox refused
    replans: int = 0
    stop_reason: str = ""
    seconds: float = 0.0
    report: Report | None = None

    @property
    def tool_calls(self) -> int:
        return sum(1 for t in self.trace if t.charged)

    def summary(self) -> dict[str, Any]:
        """What the case file and the UI show (no raw tool output)."""
        return {"mode": self.mode, "plan": self.plan, "done": self.done, "replans": self.replans,
                "tool_calls": self.tool_calls, "seconds": round(self.seconds, 3),
                "stop_reason": self.stop_reason, "refused": self.refused,
                "findings": [asdict(f) for f in self.findings],
                "trace": [asdict(t) for t in self.trace]}


def _summarise(tool: str, result: Any) -> Any:
    """Keep evidence small: a time series becomes per-signal statistics, long lists are cut."""
    if tool == "query_timeseries":
        return {"n_rows": len(result), "signals": signal_stats(result)}
    if isinstance(result, list) and len(result) > 20:
        return {"n": len(result), "last_20": result[-20:]}
    return result


def signal_stats(rows: list[dict]) -> dict[str, dict[str, float]]:
    out: dict[str, list[float]] = {}
    for r in sorted(rows, key=lambda r: r.get("t_s", 0.0)):
        out.setdefault(str(r.get("signal")), []).append(float(r.get("value", float("nan"))))
    return {s: {"n": len(v), "first": v[0], "last": v[-1], "min": min(v), "max": max(v)}
            for s, v in out.items() if v}


class Toolbox:
    """One investigator's view of the tools: role allowlist, case machine only, shared budget."""

    def __init__(self, inv: Investigation, registry: ToolRegistry, budget: Budget, role: str,
                 stopped: Callable[[], bool] = lambda: False):
        if role not in ROLE_TOOLS:
            raise ValueError(f"unknown role {role!r}")
        self.inv, self.registry, self.budget, self.role, self.stopped = inv, registry, budget, role, stopped

    @property
    def allowed(self) -> list[str]:
        return [t for t in ROLE_TOOLS[self.role] if t in self.registry.tools]

    def describe(self) -> list[dict[str, Any]]:
        return [{"name": t, "description": self.registry.tools[t].description,
                 "params": self.registry.tools[t].params} for t in self.allowed]

    def spare(self) -> int:
        """Calls left after keeping ``RESERVE_PER_ROLE`` for each investigator still planned."""
        later = [r for r in self.inv.plan if r not in self.inv.done and r != self.role]
        return self.budget.max_calls - self.budget.calls - RESERVE_PER_ROLE * len(later)

    def check(self) -> None:
        """Stop here if the kill switch is set or the case's time budget is used."""
        if self.stopped():
            raise AgentsStopped("kill switch set")
        self.budget.check_time()

    def remaining_s(self) -> float:
        return self.budget.remaining_s()

    def _audit(self, event: str, **data: Any) -> None:
        if self.registry.audit:
            self.registry.audit.append("agent", event, case=self.inv.case.case_id, role=self.role, **data)

    def _scope(self, tool: str, args: dict[str, Any]) -> None:
        c = self.inv.case
        if "machine" in args and args["machine"] != c.machine:
            raise ToolRefused(f"{tool} asked about {args['machine']!r}; this case is {c.machine!r}")
        for key, cap in MAX_K.items():
            if key in args and not (isinstance(args[key], int) and 1 <= args[key] <= cap):
                raise ToolRefused(f"{tool}: {key} must be an integer from 1 to {cap}")
        if "start_s" in args or "end_s" in args:
            lo, hi = c.start_s - LOOKBACK_S, c.end_s + SLACK_S
            a, b = args.get("start_s"), args.get("end_s")
            if not all(isinstance(x, (int, float)) for x in (a, b)) or not lo <= a <= b <= hi:
                raise ToolRefused(f"{tool}: time range must lie in [{lo:.0f}, {hi:.0f}] (the case and its lookback)")
        if tool == "get_sensor_profile" and not str(args.get("sensor", "")).startswith(c.machine):
            raise ToolRefused(f"{tool}: sensor must belong to {c.machine}")

    def call(self, tool: str, **args: Any) -> tuple[Any, str]:
        """Run one read-only tool. Returns (result, evidence id); chunk results have no evidence id."""
        self.check()
        try:
            if tool not in self.allowed:
                raise ToolRefused(f"{self.role} may not call {tool!r}")
            params = self.registry.tools[tool].params
            extra = set(args) - set(params)
            if extra:
                raise ToolRefused(f"{tool} has no parameter(s) {sorted(extra)}")
            missing = set(self.registry.tools[tool].required) - set(args)
            if missing:
                raise ToolRefused(f"{tool} needs {sorted(missing)}")
            self._scope(tool, args)
        except ToolRefused as e:
            self.inv.refused.append(str(e))
            self.inv.trace.append(ToolCallRecord(self.role, tool, args, error=str(e)))
            self._audit("tool_refused", tool=tool, args=args, reason=str(e))
            raise
        t0 = time.monotonic()
        rec = ToolCallRecord(self.role, tool, args)
        spent = self.budget.calls
        try:
            result = self.registry.call(tool, self.budget, self.inv.case.case_id, **args)   # may raise BudgetExceeded
        except Exception as e:
            if self.budget.calls > spent:            # charged and audited, then the tool failed
                rec.charged, rec.error, rec.seconds = True, f"{type(e).__name__}: {e}", time.monotonic() - t0
                self.inv.trace.append(rec)
            raise
        rec.charged, rec.seconds = True, time.monotonic() - t0
        if tool == "search_knowledge":
            for chunk_id, sha, _text in result:
                self.inv.chunks[chunk_id] = sha
        else:
            ev = Evidence("tool", f"{self.role}: {tool}({_args_text(args)})",
                          {"agent": self.role, "tool": tool, "args": args, "result": _summarise(tool, result)})
            if ev.id not in self.inv.case.evidence_ids():
                self.inv.case.evidence.append(ev)
            rec.evidence_id = ev.id
        self.inv.trace.append(rec)
        return result, rec.evidence_id

    def find(self, text: str, cites: list[str], supports: str = "none") -> None:
        self.check()
        if supports not in SUPPORTS:
            raise ValueError(f"supports must be one of {SUPPORTS}")
        self.inv.findings.append(Finding(self.role, text, [c for c in cites if c], supports))


def _args_text(args: dict[str, Any]) -> str:
    return ", ".join(f"{k}={v:.0f}" if isinstance(v, float) else f"{k}={v}" for k, v in args.items())


class Policy(Protocol):
    def investigate(self, role: str, inv: Investigation, tb: Toolbox) -> None: ...


class RulePolicy:
    """No-LLM investigators. Adaptive: later calls depend on what earlier calls returned."""

    def investigate(self, role: str, inv: Investigation, tb: Toolbox) -> None:
        (self._security if role == "security" else self._maintenance)(inv.case, tb)

    def _security(self, case: Case, tb: Toolbox) -> None:
        m = case.machine
        writes, ev_w = tb.call("get_modbus_writes", machine=m, start_s=case.start_s - LOOKBACK_S, end_s=case.end_s)
        if not writes:
            tb.find(f"No setpoint writes on {m} from {LOOKBACK_S / 60:.0f} min before the case to its end",
                    [ev_w], "fault")
            return
        card, ev_c = tb.call("get_device_card", machine=m)
        approved = set(card.get("approved_setpoints", []))
        off = [w for w in writes if approved and w.get("new") not in approved]
        foreign = [w for w in writes if str(w.get("source", "unknown")) not in ("unknown", "hmi")]
        if off or foreign:
            vals = sorted({w.get("new") for w in off})
            tb.find(f"{len(writes)} setpoint write(s) on {m}; {len(off)} off the approved recipe "
                    f"{sorted(approved)} (values {vals}); {len(foreign)} from a source other than the HMI",
                    [ev_w, ev_c], "attack")
            tech, ev_t = tb.call("get_attack_technique", technique_id="T0836")
            tb.find(f"An off-recipe parameter write matches ATT&CK for ICS {tech['id']} {tech['name']}",
                    [ev_t, ev_w], "attack")
            query = "unauthorized setpoint change modify parameter"
        elif not approved:
            tb.find(f"{len(writes)} setpoint write(s) on {m}, but the device card lists no approved recipe "
                    "to judge them against", [ev_w, ev_c], "none")
            query = "setpoint change recipe"
        else:
            tb.find(f"{len(writes)} setpoint write(s) on {m}, all on the approved recipe", [ev_w, ev_c], "none")
            query = "setpoint change recipe"
        if tb.spare() > 0:
            self._cite_knowledge(tb, query)

    def _maintenance(self, case: Case, tb: Toolbox) -> None:
        m = case.machine
        rows, ev_t = tb.call("query_timeseries", machine=m, start_s=case.start_s, end_s=case.end_s)
        st = signal_stats(rows)
        sp, me = st.get("Setpoint"), st.get("Measured")
        if sp and me:
            sp_span = sp["max"] - sp["min"]
            drift = abs(me["last"] - me["first"])
            if sp_span < 1e-9 and drift > 0:
                tb.find(f"Setpoint stayed at {sp['first']:g} while the measured value moved by {drift:.3g} "
                        "(a change with no command)", [ev_t], "fault")
            elif sp_span >= 1e-9:
                tb.find(f"Setpoint changed by {sp_span:.3g} during the case; a wear fault does not change "
                        "a setpoint", [ev_t], "none")
        hist, ev_h = tb.call("get_maintenance_history", machine=m, limit=20)
        if hist:
            last = hist[-1]
            tb.find(f"{len(hist)} earlier work order(s) on {m}; latest {last.get('date', '?')} "
                    f"{last.get('code', '?')}: {str(last.get('note', ''))[:60]}", [ev_h], "fault")
        else:
            tb.find(f"No earlier work orders on {m}", [ev_h], "none")
        if tb.spare() > 0:
            self._cite_knowledge(tb, "fault drift wear electrode")

    @staticmethod
    def _cite_knowledge(tb: Toolbox, query: str) -> None:
        hits, _ = tb.call("search_knowledge", query=query, k=2)
        for chunk_id, _sha, text in hits:
            tb.find(f"Reference: {text[:80]}", [chunk_id], "none")


def next_role(inv: Investigation, max_replans: int = 2) -> str:
    """Coordinator. Returns the next investigator, or "reporter" when the plan is done."""
    d = inv.case.decision
    if not inv.plan:
        inv.plan = (["security"] if d in ("attack", "cannot_tell") else []) + \
                   (["maintenance"] if d in ("fault", "cannot_tell") else [])
    pending = [r for r in inv.plan if r not in inv.done]
    if pending:
        return pending[0]
    # Re-plan once a lone investigator found nothing for its side: ask the other side.
    if inv.replans < max_replans and len(inv.plan) == 1 and not inv.stop_reason:
        side = {"security": "attack", "maintenance": "fault"}[inv.plan[0]]
        if not any(f.supports == side for f in inv.findings):
            inv.plan.append("maintenance" if inv.plan[0] == "security" else "security")
            inv.replans += 1
            return inv.plan[-1]
    return "reporter"


def report_from(inv: Investigation) -> Report:
    """Reporter: deterministic. The LLM never writes the label or the next steps."""
    case = inv.case
    votes = {s: sum(1 for f in inv.findings if f.supports == s) for s in ("attack", "fault")}
    # Asymmetric: the team may escalate towards attack, never relax towards fault. Fault-only
    # findings on an attack case make it "cannot tell" (both teams look); fault stays fault.
    label = case.decision
    if votes["attack"] and not votes["fault"]:
        label = "attack"
    elif votes["fault"] and not votes["attack"] and case.decision == "attack":
        label = "cannot_tell"
    claims = [Claim(e.summary, [e.id]) for e in case.evidence if e.kind != "tool"]
    claims += [Claim(f.text, list(f.cites)) for f in inv.findings]
    steps = {"attack": SECURITY_STEPS, "fault": MAINTENANCE_STEPS}.get(
        label, SECURITY_STEPS[:1] + MAINTENANCE_STEPS[:1])
    return Report(case_id=case.case_id, label=label, confidence=case.confidence, claims=claims,
                  next_steps=list(steps), cited_chunks=dict(inv.chunks))   # every retrieved chunk, cited or not:
    # the gate's hash and injection checks must see what the agents read, not only what they cite


def run_step(inv: Investigation, role: str, registry: ToolRegistry, budget: Budget, policy: Policy,
             stopped: Callable[[], bool]) -> None:
    """Run one investigator; budget and kill-switch stops end the team's work, not the case."""
    try:
        policy.investigate(role, inv, Toolbox(inv, registry, budget, role, stopped))
    except BudgetExceeded as e:
        inv.stop_reason = str(e)
    except AgentsStopped as e:
        inv.stop_reason = str(e)
    except ToolRefused:
        pass                    # already recorded in inv.refused; the investigator's turn ends
    except Exception as e:      # a broken model or tool must not stop detection: report what we have
        inv.refused.append(f"{role}: investigator failed ({type(e).__name__}: {e})")
        inv.stop_reason = f"{role} investigator failed"
    inv.done.append(role)


def run_team(case: Case, registry: ToolRegistry, budget: Budget, policy: Policy | None = None,
             stopped: Callable[[], bool] = lambda: False, max_replans: int = 2) -> Investigation:
    policy = policy or RulePolicy()
    case.evidence = [e for e in case.evidence if e.kind != "tool"]   # each investigation reads afresh
    inv = Investigation(case)
    t0 = time.monotonic()
    budget.start()
    while not inv.stop_reason:
        if stopped():
            inv.stop_reason = "kill switch set"
            break
        role = next_role(inv, max_replans)
        if role == "reporter":
            break
        run_step(inv, role, registry, budget, policy, stopped)
    inv.report = report_from(inv)
    inv.seconds = time.monotonic() - t0
    return inv
