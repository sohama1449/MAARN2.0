"""Typed shared state for the AgriMind LangGraph workflow."""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class AgentResult(TypedDict, total=False):
    agent: str
    status: str  # success | partial | skipped | unavailable | failed
    inputs_used: dict[str, Any]
    output: dict[str, Any]
    sources: list[dict[str, Any]]
    timestamp: str
    started_at: str
    finished_at: str
    missing_information: list[str]
    errors: list[str]
    limitations: list[str]


class FarmState(TypedDict, total=False):
    # Inputs (set by the backend from the authenticated session - never from the LLM)
    request: dict[str, Any]  # {mode, question, language, farm_id, crop_cycle_id}
    # Built by nodes
    intents: list[str]
    plan: list[str]
    context: dict[str, Any]
    weather: dict[str, Any]
    # Parallel specialist outputs are merged with a list-append reducer
    agent_results: Annotated[list[AgentResult], operator.add]
    trace: Annotated[list[dict[str, Any]], operator.add]
    final_report: dict[str, Any]
