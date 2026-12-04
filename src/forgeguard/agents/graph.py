"""Entry point for case investigation, and the LangGraph wiring of the team (phase 2).

``investigate`` picks how a case is investigated:

* ``mode="pipeline"``                 -> the fixed pipeline (RQ5 baseline, ``pipeline.py``)
* ``mode="team"``, ``llm="none"``     -> the agent team with rule investigators (any PC)
* ``mode="team"``, ``llm="ollama:<model>"`` -> the agent team with a local LLM proposing tool calls
* kill switch set                     -> the fixed pipeline; the team does not start

``build_graph`` wires the same nodes (``team.next_role``, ``team.run_step``,
``team.report_from``) into LangGraph when it is installed (requirements/full.txt), so the
plain loop in ``team.run_team`` and the graph run the same logic. Guard rails do not depend
on the model: role tool allowlists, one budget per case (6 calls / 60 s), at most
``max_replans`` re-plans, the kill switch between tool calls, and the deterministic trust gate
on the output.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, TypedDict

from forgeguard.agents.pipeline import run_fixed
from forgeguard.agents.team import Investigation, Policy, RulePolicy, next_role, report_from, run_step, run_team
from forgeguard.agents.tools import Budget, ToolRegistry
from forgeguard.cases.builder import Case


class GraphState(TypedDict, total=False):
    inv: Investigation
    next: str


def build_graph(registry: ToolRegistry, budget: Budget, policy: Policy | None = None,
                stopped: Callable[[], bool] = lambda: False, max_replans: int = 2):
    """Compiled LangGraph app: coordinator -> {security, maintenance} -> coordinator ... -> reporter."""
    from langgraph.graph import END, START, StateGraph

    policy = policy or RulePolicy()

    def coordinator(state: GraphState) -> GraphState:
        inv = state["inv"]
        if inv.stop_reason:
            return {"inv": inv, "next": "reporter"}
        if stopped():
            inv.stop_reason = "kill switch set"
            return {"inv": inv, "next": "reporter"}
        return {"inv": inv, "next": next_role(inv, max_replans)}

    def investigator(role: str):
        def node(state: GraphState) -> GraphState:
            run_step(state["inv"], role, registry, budget, policy, stopped)
            return {"inv": state["inv"]}
        return node

    def reporter(state: GraphState) -> GraphState:
        state["inv"].report = report_from(state["inv"])
        return {"inv": state["inv"]}

    g = StateGraph(GraphState)
    g.add_node("coordinator", coordinator)
    g.add_node("security", investigator("security"))
    g.add_node("maintenance", investigator("maintenance"))
    g.add_node("reporter", reporter)
    g.add_edge(START, "coordinator")
    g.add_conditional_edges("coordinator", lambda s: s["next"],
                            {"security": "security", "maintenance": "maintenance", "reporter": "reporter"})
    g.add_edge("security", "coordinator")
    g.add_edge("maintenance", "coordinator")
    g.add_edge("reporter", END)
    return g.compile()


def run_graph(case: Case, registry: ToolRegistry, budget: Budget, policy: Policy | None = None,
              stopped: Callable[[], bool] = lambda: False, max_replans: int = 2) -> Investigation:
    inv = Investigation(case)
    t0 = time.monotonic()
    budget.start()
    app = build_graph(registry, budget, policy, stopped, max_replans)
    out: Any = app.invoke({"inv": inv}, {"recursion_limit": 25})
    inv = out["inv"]
    inv.seconds = time.monotonic() - t0
    return inv


def investigate(case: Case, registry: ToolRegistry, budget: Budget, llm: str = "none",
                agents_stopped: bool | Callable[[], bool] = False, mode: str = "team",
                max_replans: int = 2, policy: Policy | None = None) -> Investigation:
    stopped = agents_stopped if callable(agents_stopped) else (lambda: bool(agents_stopped))
    if mode == "pipeline" or stopped():
        t0 = time.monotonic()
        inv = Investigation(case, mode="pipeline", stop_reason="kill switch set" if stopped() else "")
        inv.report = run_fixed(case, registry, budget)
        inv.seconds = time.monotonic() - t0
        return inv
    if mode != "team":
        raise ValueError(f"mode must be 'team' or 'pipeline', not {mode!r}")
    if policy is None:
        from forgeguard.agents.llm import make_policy
        policy = make_policy(llm)
    return run_team(case, registry, budget, policy, stopped, max_replans)
