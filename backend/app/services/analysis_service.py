"""Runs the LangGraph workflow for an authenticated farmer and persists the results."""
from __future__ import annotations

import time
import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.agents import runtime
from app.core.database import SessionLocal
from app.models import AgentExecution, AnalysisReport, Recommendation, User


def _dt(v: str | None) -> datetime | None:
    return datetime.fromisoformat(v) if v else None


def run_analysis(db: Session, user: User, *, mode: str, question: str | None, language: str,
                 farm_id: int | None, crop_cycle_id: int | None, history: list[dict] | None = None) -> AnalysisReport:
    from app.agents.graph import run  # imported lazily so the app can start even if LangGraph import fails

    request = {"mode": mode, "question": question, "language": language, "farm_id": farm_id,
               "crop_cycle_id": crop_cycle_id, "history": history or []}
    started = time.perf_counter()
    with runtime.register(user.id, SessionLocal) as run_id:
        request["run_id"] = run_id
        final, checkpoints = run(request, run_id=run_id, thread_id=f"user-{user.id}-{uuid.uuid4().hex[:12]}")
    duration = int((time.perf_counter() - started) * 1000)
    report_data = final.get("final_report", {})
    report_data["workflow"] = {"engine": "langgraph.StateGraph", "trace": final.get("trace", []),
                               "checkpoints_recorded": checkpoints, "duration_ms": duration}
    ctx_farm = (report_data.get("farm") or {}).get("id")
    ctx_cycle = (report_data.get("crop_cycle") or {}).get("id")
    report = AnalysisReport(
        owner_id=user.id, farm_id=ctx_farm, crop_cycle_id=ctx_cycle,
        report_type="farm_analysis" if mode == "analysis" else "chat",
        question=question, language=language, status=report_data.get("status", "completed"),
        routed_agents=final.get("plan", []), final_report=report_data, duration_ms=duration,
    )
    db.add(report)
    db.flush()
    for r in final.get("agent_results", []):
        db.add(AgentExecution(
            report_id=report.id, agent_name=r.get("agent", "unknown"), status=r.get("status", "failed"),
            inputs_used=r.get("inputs_used", {}), output=r.get("output", {}), sources=r.get("sources", []),
            missing_information=r.get("missing_information", []), errors=r.get("errors", []),
            limitations=r.get("limitations", []), started_at=_dt(r.get("started_at")), finished_at=_dt(r.get("finished_at")),
        ))
    if mode == "analysis":
        for rec in report_data.get("recommendations", []):
            db.add(Recommendation(report_id=report.id, owner_id=user.id, farm_id=ctx_farm, priority=rec["priority"],
                                  category=rec["category"], title=rec["title"][:255], detail=rec["detail"],
                                  evidence=rec.get("evidence", []), basis=rec.get("basis", "rule")))
    db.commit()
    db.refresh(report)
    return report


def report_out(report: AnalysisReport, include_executions: bool = True) -> dict:
    out = {
        "id": report.id, "report_type": report.report_type, "question": report.question, "language": report.language,
        "status": report.status, "farm_id": report.farm_id, "crop_cycle_id": report.crop_cycle_id,
        "routed_agents": report.routed_agents, "duration_ms": report.duration_ms, "created_at": report.created_at,
        "report": report.final_report,
    }
    if include_executions:
        out["executions"] = [
            {"agent": e.agent_name, "status": e.status, "inputs_used": e.inputs_used, "output": e.output,
             "sources": e.sources, "missing_information": e.missing_information, "errors": e.errors,
             "limitations": e.limitations, "started_at": e.started_at, "finished_at": e.finished_at}
            for e in report.executions
        ]
    return out
