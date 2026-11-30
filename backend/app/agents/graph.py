"""LangGraph StateGraph wiring for AgriMind AI.

    START -> intent_router -> farm_context --(needs weather?)--> weather_agent -> dispatch
                                           \\-------------------------------> dispatch
    dispatch --(conditional fan-out, parallel)--> [selected specialist agents] -> decision_engine -> END
    dispatch --(nothing selected)--> decision_engine

Specialists run in parallel in one super-step; their AgentResults are merged by
the ``operator.add`` reducer on ``agent_results``. The decision engine runs once
after all selected specialists finish. A MemorySaver checkpointer records every
step under a per-run thread id.
"""
from __future__ import annotations

from functools import lru_cache

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.agents import nodes
from app.agents.state import FarmState

SPECIALIST_NODES = {
    "soil_agent": nodes.soil_agent,
    "crop_planning_agent": nodes.crop_planning_agent,
    "crop_health_agent": nodes.crop_health_agent,
    "pest_risk_agent": nodes.pest_risk_agent,
    "irrigation_agent": nodes.irrigation_agent,
    "nutrient_agent": nodes.nutrient_agent,
    "market_agent": nodes.market_agent,
    "agronomy_rag_agent": nodes.agronomy_rag_agent,
    "economics_agent": nodes.economics_agent,
    "scheme_agent": nodes.scheme_agent,
    "harvest_agent": nodes.harvest_agent,
}


def route_after_context(state: FarmState) -> str:
    ctx = state.get("context", {})
    if ctx.get("needs_weather") and ctx.get("farm"):
        return "weather_agent"
    return "dispatch"


def route_specialists(state: FarmState) -> list[str]:
    plan = [p for p in state.get("plan", []) if p in SPECIALIST_NODES]
    return plan or ["decision_engine"]


def build_graph() -> StateGraph:
    g = StateGraph(FarmState)
    g.add_node("intent_router", nodes.intent_router)
    g.add_node("farm_context", nodes.farm_context)
    g.add_node("weather_agent", nodes.weather_agent)
    g.add_node("dispatch", nodes.dispatch)
    for name, fn in SPECIALIST_NODES.items():
        g.add_node(name, fn)
    g.add_node("decision_engine", nodes.decision_engine)

    g.add_edge(START, "intent_router")
    g.add_edge("intent_router", "farm_context")
    g.add_conditional_edges("farm_context", route_after_context, {"weather_agent": "weather_agent", "dispatch": "dispatch"})
    g.add_edge("weather_agent", "dispatch")
    g.add_conditional_edges("dispatch", route_specialists, [*SPECIALIST_NODES, "decision_engine"])
    for name in SPECIALIST_NODES:
        g.add_edge(name, "decision_engine")
    g.add_edge("decision_engine", END)
    return g


_checkpointer = MemorySaver()


@lru_cache
def compiled_graph():
    return build_graph().compile(checkpointer=_checkpointer)


def run(request: dict, run_id: str, thread_id: str) -> tuple[FarmState, int]:
    """Execute the graph. Returns (final_state, number_of_checkpoints_recorded)."""
    graph = compiled_graph()
    config = {"configurable": {"thread_id": thread_id, "run_id": run_id}, "recursion_limit": 40}
    final = graph.invoke({"request": request, "agent_results": [], "trace": []}, config=config)
    try:
        checkpoints = sum(1 for _ in graph.get_state_history({"configurable": {"thread_id": thread_id}}))
    except Exception:  # pragma: no cover - informational only
        checkpoints = 0
    # The persisted AnalysisReport is the durable record; free in-memory checkpoints.
    delete = getattr(_checkpointer, "delete_thread", None)
    if callable(delete):
        delete(thread_id)
    return final, checkpoints


def mermaid() -> str:
    return compiled_graph().get_graph().draw_mermaid()
