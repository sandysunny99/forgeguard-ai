"""Investigating agents (phase 2): coordinator -> security / maintenance -> reporter.

Built with LangGraph when it is installed (requirements/full.txt). The skeleton keeps the
graph shape and the guard rails; the LLM step is a plug-in:

* ``llm: none``           -> the fixed pipeline runs (no model needed, works on any PC)
* ``llm: ollama:<model>`` -> a local model through Ollama (Qwen3.5-9B for 8-16 GB GPUs)
* ``llm: api``            -> a hosted model; never send plant data you may not share

Guard rails that do not depend on the model:
* tools come only from the read-only ``ToolRegistry`` with a pinned manifest;
* budget: 6 tool calls, 60 s, 2 re-plans per case;
* the kill switch stops this graph, not detection;
* the output is a ``Report`` that the deterministic trust gate checks.
"""

from __future__ import annotations

from typing import Any, TypedDict

from forgeguard.agents.pipeline import run_fixed
from forgeguard.agents.tools import Budget, ToolRegistry
from forgeguard.cases.builder import Case
from forgeguard.gate.trust_gate import Report


class CaseState(TypedDict, total=False):
    case: Case
    plan: list[str]
    findings: dict[str, Any]
    replans: int
    report: Report


def build_graph(registry: ToolRegistry, budget: Budget, llm: Any = None, max_replans: int = 2):
    """Return a compiled LangGraph app. Nodes are stubs to fill in during weeks 5-6."""
    from langgraph.graph import END, START, StateGraph

    def coordinator(state: CaseState) -> CaseState:
        case = state["case"]
        plan = ["security"] if case.decision in ("attack", "cannot_tell") else []
        plan += ["maintenance"] if case.decision in ("fault", "cannot_tell") else []
        return {"plan": plan, "findings": {}, "replans": state.get("replans", 0)}

    def security(state: CaseState) -> CaseState:
        # TODO(week 5): ask the LLM which read-only tools to call (get_modbus_writes,
        # get_attack_technique ...). Every call goes through registry.call(..., budget).
        return {"findings": {**state.get("findings", {}), "security": "not run (stub)"}}

    def maintenance(state: CaseState) -> CaseState:
        return {"findings": {**state.get("findings", {}), "maintenance": "not run (stub)"}}

    def reporter(state: CaseState) -> CaseState:
        return {"report": run_fixed(state["case"], registry, budget)}

    g = StateGraph(CaseState)
    g.add_node("coordinator", coordinator)
    g.add_node("security", security)
    g.add_node("maintenance", maintenance)
    g.add_node("reporter", reporter)
    g.add_edge(START, "coordinator")
    g.add_edge("coordinator", "security")
    g.add_edge("security", "maintenance")
    g.add_edge("maintenance", "reporter")
    g.add_edge("reporter", END)
    return g.compile()


def investigate(case: Case, registry: ToolRegistry, budget: Budget, llm: str = "none",
                agents_stopped: bool = False) -> Report:
    if agents_stopped or llm == "none":
        return run_fixed(case, registry, budget)
    app = build_graph(registry, budget)
    return app.invoke({"case": case})["report"]
