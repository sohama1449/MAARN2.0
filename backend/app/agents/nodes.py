"""Specialist agent nodes for the AgriMind LangGraph workflow.

Rules followed by every node:
* Only data belonging to the authenticated user (runtime.user_id) is read.
* Measurements, prices and weather come from records or identified external
  sources; deterministic Python does all arithmetic and classification.
* Each node returns a structured AgentResult (agent, status, inputs, output,
  sources, timestamp, missing information, errors, limitations).
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone
from typing import Any

from app.agents import runtime
from app.agents.state import AgentResult, FarmState
from app.domain import agro_rules, soil as soil_rules
from app.domain.units import to_hectares
from app.models import (
    Crop,
    CropCycle,
    CropObservation,
    Farm,
    FarmActivity,
    FertilizerApplication,
    IrrigationRecord,
    SoilReport,
)
from app.services import llm_service, market_service, rag_service, weather_service
from app.services.farm_service import cycle_economics

log = logging.getLogger("agrimind.agents")

SPECIALISTS = [
    "soil_agent", "crop_planning_agent", "crop_health_agent", "pest_risk_agent", "irrigation_agent",
    "nutrient_agent", "market_agent", "agronomy_rag_agent", "economics_agent", "scheme_agent", "harvest_agent",
]
WEATHER_DEPENDENT = {"pest_risk_agent", "irrigation_agent", "harvest_agent", "crop_planning_agent"}

INTENT_KEYWORDS: dict[str, list[str]] = {
    "weather": ["weather", "rain", "temperature", "forecast", "humidity", "wind", "हवामान", "पाऊस", "मौसम", "बारिश", "तापमान"],
    "soil": ["soil", " ph", "nitrogen", "phosphorus", "potassium", "organic carbon", "माती", "मृदा", "मिट्टी"],
    "crop_planning": ["which crop", "what crop", "crop to grow", "sow", "plan", "variety", "पेरणी", "बुवाई", "कौन सी फसल", "कोणते पीक"],
    "crop_health": ["disease", "leaf", "spot", "yellow", "wilt", "symptom", "rot", "रोग", "पाने", "पत्ती", "बीमारी"],
    "pest_risk": ["pest", "insect", "worm", "aphid", "spray", "caterpillar", "कीड", "कीट", "फवारणी", "छिड़काव"],
    "irrigation": ["irrigat", "water", "पाणी", "सिंचन", "सिंचाई", "पानी"],
    "nutrient": ["fertili", "urea", "dap", "npk", "manure", "nutrient", "खत", "उर्वरक", "खाद"],
    "market": ["price", "market", "mandi", "rate", "sell", "भाव", "बाजार", "मंडी", "दर"],
    "economics": ["cost", "profit", "expense", "loss", "income", "break-even", "breakeven", "खर्च", "नफा", "लागत", "मुनाफा"],
    "scheme": ["scheme", "subsidy", "yojana", "government", "pm-kisan", "insurance", "योजना", "अनुदान", "सब्सिडी"],
    "harvest": ["harvest", "maturity", "yield", "कापणी", "कटाई", "उत्पादन"],
}
INTENT_TO_AGENTS = {
    "weather": [],
    "soil": ["soil_agent", "nutrient_agent"],
    "crop_planning": ["crop_planning_agent", "soil_agent"],
    "crop_health": ["crop_health_agent", "pest_risk_agent", "agronomy_rag_agent"],
    "pest_risk": ["pest_risk_agent", "crop_health_agent", "agronomy_rag_agent"],
    "irrigation": ["irrigation_agent"],
    "nutrient": ["nutrient_agent", "soil_agent", "agronomy_rag_agent"],
    "market": ["market_agent"],
    "economics": ["economics_agent"],
    "scheme": ["scheme_agent"],
    "harvest": ["harvest_agent", "market_agent"],
    "agronomy": ["agronomy_rag_agent"],
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _result(agent: str, started: str, *, status: str = "success", inputs: dict | None = None, output: dict | None = None,
            sources: list | None = None, missing: list | None = None, errors: list | None = None,
            limitations: list | None = None) -> AgentResult:
    return AgentResult(
        agent=agent, status=status, inputs_used=inputs or {}, output=output or {}, sources=sources or [],
        timestamp=_now(), started_at=started, finished_at=_now(), missing_information=missing or [],
        errors=errors or [], limitations=limitations or [],
    )


def _safe(agent: str):
    """Decorator: a failing specialist reports status=failed instead of breaking the graph."""
    def wrap(fn):
        def inner(state: FarmState, config: dict | None = None):
            started = _now()
            try:
                res = fn(state, config, started)
            except Exception as exc:  # noqa: BLE001 - reported in the agent output
                log.exception("Agent %s failed", agent)
                res = _result(agent, started, status="failed", errors=[f"{exc.__class__.__name__}: {exc}"[:300]])
            return {"agent_results": [res], "trace": [{"node": agent, "status": res["status"], "at": res["finished_at"]}]}
        inner.__name__ = fn.__name__
        return inner
    return wrap


# ── 1. Intent Router ─────────────────────────────────────────────────────
def classify_keywords(question: str) -> list[str]:
    q = f" {question.lower()} "
    return [intent for intent, words in INTENT_KEYWORDS.items() if any(w in q for w in words)]


def intent_router(state: FarmState, config: dict | None = None) -> dict:
    req = state.get("request", {})
    mode = req.get("mode", "analysis")
    question = (req.get("question") or "").strip()
    method = "full_analysis"
    if mode == "analysis" and not question:
        intents = ["weather", "soil", "crop_health", "pest_risk", "irrigation", "nutrient", "market", "economics", "harvest"]
    else:
        intents = classify_keywords(question)
        method = "keywords"
        if not intents and llm_service.status()["configured"]:
            try:
                r = llm_service.chat(
                    [{"role": "system", "content": "Classify the farmer's question. Return JSON {\"intents\": [...]} using only: "
                      + ", ".join(INTENT_TO_AGENTS) + "."},
                     {"role": "user", "content": question[:1000]}],
                    max_tokens=60, json_mode=True, temperature=0,
                )
                intents = [i for i in r.json().get("intents", []) if i in INTENT_TO_AGENTS]
                method = "groq_classifier"
            except (llm_service.LLMUnavailable, llm_service.LLMNotConfigured, AttributeError):
                intents = []
        if not intents:
            intents = ["agronomy"]
            method = "fallback_agronomy"
    plan: list[str] = []
    for i in intents:
        for a in INTENT_TO_AGENTS.get(i, []):
            if a not in plan:
                plan.append(a)
    if mode == "analysis" and not question:
        plan = [a for a in SPECIALISTS if a not in {"scheme_agent", "agronomy_rag_agent", "crop_planning_agent"}]
    needs_weather = "weather" in intents or any(a in WEATHER_DEPENDENT for a in plan)
    return {
        "intents": intents,
        "plan": plan,
        "context": {"needs_weather": needs_weather},
        "trace": [{"node": "intent_router", "status": "success", "at": _now(),
                   "intents": intents, "plan": plan, "method": method}],
    }


# ── 2. Farm Context Agent ────────────────────────────────────────────────
def _iso(d) -> str | None:
    return d.isoformat() if d else None


def farm_context(state: FarmState, config: dict | None = None) -> dict:
    rt = runtime.get(config, state)
    with rt.session() as db:
        return _farm_context(state, db, rt.user_id)


def _farm_context(state: FarmState, db, uid: int) -> dict:
    started = _now()
    req = state.get("request", {})
    missing: list[str] = []
    farm = None
    cycle = None
    if req.get("crop_cycle_id"):
        cycle = db.query(CropCycle).filter_by(id=req["crop_cycle_id"], owner_id=uid).first()
        if cycle:
            farm = db.query(Farm).filter_by(id=cycle.farm_id, owner_id=uid).first()
    if farm is None and req.get("farm_id"):
        farm = db.query(Farm).filter_by(id=req["farm_id"], owner_id=uid).first()
    if farm is None:
        farm = db.query(Farm).filter(Farm.owner_id == uid, Farm.archived_at.is_(None)).order_by(Farm.created_at).first()
    if farm is not None and cycle is None:
        cycle = (db.query(CropCycle).filter(CropCycle.owner_id == uid, CropCycle.farm_id == farm.id,
                                            CropCycle.status.in_(["active", "planned", "harvested"]))
                 .order_by(CropCycle.created_at.desc()).first())
    ctx: dict[str, Any] = {"needs_weather": state.get("context", {}).get("needs_weather", False)}
    if farm is None:
        missing.append("No farm registered")
        ctx.update({"farm": None, "crop_cycle": None})
    else:
        ctx["farm"] = {
            "id": farm.id, "name": farm.name, "district": farm.district, "state": farm.state,
            "area": float(farm.area), "area_unit": farm.area_unit, "area_hectares": round(to_hectares(float(farm.area), farm.area_unit), 4),
            "soil_type": farm.soil_type, "irrigation_available": farm.irrigation_available,
            "irrigation_sources": farm.irrigation_sources, "has_coordinates": farm.latitude is not None,
        }
        if farm.latitude is None:
            missing.append("Farm coordinates (needed for weather)")
        soil = db.query(SoilReport).filter_by(owner_id=uid, farm_id=farm.id).order_by(SoilReport.tested_on.desc()).first()
        ctx["soil_report"] = None if soil is None else {
            "id": soil.id, "tested_on": _iso(soil.tested_on), "laboratory": soil.laboratory,
            **{k: getattr(soil, k) for k in soil_rules.VALID_RANGES}, "texture": soil.texture,
        }
        if soil is None:
            missing.append("Soil test report")
        today = date.today()
        acts = (db.query(FarmActivity).filter(FarmActivity.owner_id == uid, FarmActivity.farm_id == farm.id,
                                              FarmActivity.status == "planned").order_by(FarmActivity.scheduled_date).limit(20).all())
        ctx["planned_activities"] = [{"id": a.id, "title": a.title, "type": a.activity_type,
                                      "scheduled_date": _iso(a.scheduled_date), "overdue": a.scheduled_date < today} for a in acts]
        if cycle is None:
            missing.append("Active crop cycle")
            ctx["crop_cycle"] = None
        else:
            crop = db.get(Crop, cycle.crop_id) if cycle.crop_id else None
            ctx["crop_cycle"] = {
                "id": cycle.id, "crop_name": cycle.crop_name, "variety": cycle.variety_name, "season": cycle.season,
                "status": cycle.status, "current_stage": cycle.current_stage, "growth_stages": cycle.growth_stages,
                "sowing_date": _iso(cycle.sowing_date), "expected_harvest_date": _iso(cycle.expected_harvest_date),
                "days_since_sowing": (today - cycle.sowing_date).days if cycle.sowing_date else None,
                "area": float(cycle.area), "area_unit": cycle.area_unit, "harvest_readiness": cycle.harvest_readiness,
                "estimated_yield": cycle.estimated_yield, "estimated_yield_unit": cycle.estimated_yield_unit,
            }
            ctx["crop_reference"] = None if crop is None else {
                "name": crop.name, "ph_min": crop.ph_min, "ph_max": crop.ph_max, "temp_min_c": crop.temp_min_c,
                "temp_max_c": crop.temp_max_c, "duration_days_min": crop.duration_days_min,
                "duration_days_max": crop.duration_days_max, "source_title": crop.source_title, "source_url": crop.source_url,
            }
            obs = (db.query(CropObservation).filter_by(owner_id=uid, crop_cycle_id=cycle.id)
                   .order_by(CropObservation.observed_on.desc()).limit(30).all())
            ctx["observations"] = [{"id": o.id, "observed_on": _iso(o.observed_on), "observation_type": o.observation_type,
                                    "pest_or_disease_name": o.pest_or_disease_name, "symptoms": o.symptoms,
                                    "severity": o.severity, "affected_area_pct": o.affected_area_pct,
                                    "ai_screening": o.ai_screening} for o in obs]
            last_irr = (db.query(IrrigationRecord).filter_by(owner_id=uid, crop_cycle_id=cycle.id)
                        .order_by(IrrigationRecord.irrigated_on.desc()).first())
            ctx["last_irrigation"] = _iso(last_irr.irrigated_on) if last_irr else None
            ferts = (db.query(FertilizerApplication).filter_by(owner_id=uid, crop_cycle_id=cycle.id)
                     .order_by(FertilizerApplication.applied_on).all())
            ctx["fertilizer_applications"] = [{"product": f.product_name, "composition": f.nutrient_composition,
                                               "quantity": f.quantity, "unit": f.unit, "applied_on": _iso(f.applied_on)} for f in ferts]
    res = _result("farm_context_agent", started, status="success" if farm else "partial",
                  inputs={"farm_id": req.get("farm_id"), "crop_cycle_id": req.get("crop_cycle_id")},
                  output={"farm": ctx.get("farm"), "crop_cycle": ctx.get("crop_cycle")},
                  sources=[{"type": "farmer_records", "description": "Your AgriMind farm records"}], missing=missing)
    return {"context": ctx, "agent_results": [res],
            "trace": [{"node": "farm_context", "status": res["status"], "at": res["finished_at"]}]}


# ── 3. Weather Agent ─────────────────────────────────────────────────────
def weather_agent(state: FarmState, config: dict | None = None) -> dict:
    started = _now()
    ctx = state.get("context", {})
    farm_info = ctx.get("farm")
    if not farm_info:
        res = _result("weather_agent", started, status="skipped", missing=["No farm registered"])
        return {"weather": {"status": "unavailable"}, "agent_results": [res],
                "trace": [{"node": "weather_agent", "status": "skipped", "at": _now()}]}
    rt = runtime.get(config, state)
    with rt.session() as db:
        farm = db.query(Farm).filter_by(id=farm_info["id"], owner_id=rt.user_id).first()
        w = weather_service.farm_weather(db, farm)
    if w["status"] == "current":
        d = w["data"]
        output = {"current": d["current"], "next_days": d["daily"][:7], "retrieved_at": w["retrieved_at"]}
        res = _result("weather_agent", started, inputs={"farm_id": farm.id}, output=output,
                      sources=[{**w["source"], "retrieved_at": w["retrieved_at"]}],
                      limitations=["Forecasts are model estimates for the farm coordinates, not on-farm measurements."])
    else:
        res = _result("weather_agent", started, status="unavailable", inputs={"farm_id": farm.id},
                      output={"last_successful": w.get("last_successful")}, sources=[w["source"]],
                      missing=[w.get("reason", "Weather unavailable")], errors=[w.get("reason", "")])
    return {"weather": w, "agent_results": [res], "trace": [{"node": "weather_agent", "status": res["status"], "at": _now()}]}


def dispatch(state: FarmState, config: dict | None = None) -> dict:
    return {"trace": [{"node": "dispatch", "status": "success", "at": _now(), "fan_out": state.get("plan", [])}]}


def _current_weather(state: FarmState) -> dict | None:
    w = state.get("weather") or {}
    return w.get("data") if w.get("status") == "current" else None


# ── 4. Soil Intelligence Agent ───────────────────────────────────────────
@_safe("soil_intelligence_agent")
def soil_agent(state: FarmState, config, started) -> AgentResult:
    ctx = state.get("context", {})
    soil = ctx.get("soil_report")
    if not soil:
        return _result("soil_intelligence_agent", started, status="skipped", missing=["Soil test report not recorded"])
    ref = ctx.get("crop_reference") or {}
    crop_range = (ref.get("ph_min"), ref.get("ph_max")) if ref.get("ph_min") is not None else None
    interp = soil_rules.interpret(soil, crop_range)
    sources = [{"type": "farmer_record", "description": f"Soil test dated {soil['tested_on']}"
                + (f" ({soil['laboratory']})" if soil.get("laboratory") else "")}, soil_rules.SOURCE]
    if crop_range:
        sources.append({"title": ref.get("source_title"), "url": ref.get("source_url"), "description": "Crop pH range"})
    return _result("soil_intelligence_agent", started, status="success" if not interp["missing"] else "partial",
                   inputs={"soil_report_id": soil["id"]}, output=interp, sources=sources,
                   missing=interp["missing"],
                   limitations=["Classification uses general Soil Health Card limits, not crop-specific targets."])


# ── 5. Crop Planning Agent ───────────────────────────────────────────────
@_safe("crop_planning_agent")
def crop_planning_agent(state: FarmState, config, started) -> AgentResult:
    rt = runtime.get(config, state)
    ctx = state.get("context", {})
    with rt.session() as db:
        crops = db.query(Crop).filter(Crop.is_active.is_(True)).all()
        db.expunge_all()
    if not crops:
        return _result("crop_planning_agent", started, status="unavailable",
                       missing=["No verified crop reference data has been installed by the administrator"],
                       limitations=["Crop suitability needs reference crop requirements with identified sources."])
    soil = ctx.get("soil_report") or {}
    farm = ctx.get("farm") or {}
    w = _current_weather(state)
    tmax = [d["temperature_2m_max"] for d in (w or {}).get("daily", []) if d.get("temperature_2m_max") is not None]
    tmin = [d["temperature_2m_min"] for d in (w or {}).get("daily", []) if d.get("temperature_2m_min") is not None]
    evaluations = []
    for c in crops:
        checks, unknown = [], []
        if soil.get("ph") is not None and c.ph_min is not None and c.ph_max is not None:
            checks.append({"factor": "soil pH", "ok": c.ph_min <= soil["ph"] <= c.ph_max,
                           "detail": f"Soil pH {soil['ph']} vs crop range {c.ph_min}-{c.ph_max}"})
        else:
            unknown.append("soil pH")
        if farm.get("soil_type") and c.suitable_soils:
            ok = any(farm["soil_type"].lower() in s.lower() or s.lower() in farm["soil_type"].lower() for s in c.suitable_soils)
            checks.append({"factor": "soil type", "ok": ok, "detail": f"{farm['soil_type']} vs {', '.join(c.suitable_soils)}"})
        else:
            unknown.append("soil type")
        if tmax and tmin and c.temp_min_c is not None and c.temp_max_c is not None:
            avg = (sum(tmax) / len(tmax) + sum(tmin) / len(tmin)) / 2
            checks.append({"factor": "7-day forecast temperature", "ok": c.temp_min_c <= avg <= c.temp_max_c,
                           "detail": f"Forecast mean {avg:.1f}°C vs crop range {c.temp_min_c}-{c.temp_max_c}°C"})
        else:
            unknown.append("temperature")
        passed = sum(1 for ch in checks if ch["ok"])
        evaluations.append({"crop": c.name, "checks": checks, "passed": passed, "evaluated": len(checks),
                            "not_evaluated": unknown, "source": {"title": c.source_title, "url": c.source_url}})
    evaluations.sort(key=lambda e: (e["passed"] == e["evaluated"] and e["evaluated"] > 0, e["passed"], e["evaluated"]), reverse=True)
    return _result("crop_planning_agent", started, inputs={"reference_crops": len(crops)},
                   output={"evaluations": evaluations[:10]},
                   sources=[e["source"] for e in evaluations[:10]],
                   missing=[] if soil else ["Soil test report"],
                   limitations=["Suitability is a rule-based screen of recorded requirements; it does not predict yield or profit.",
                                "A short-range forecast is not a seasonal climate assessment."])


# ── 6. Crop Health Agent ─────────────────────────────────────────────────
@_safe("crop_health_agent")
def crop_health_agent(state: FarmState, config, started) -> AgentResult:
    ctx = state.get("context", {})
    if not ctx.get("crop_cycle"):
        return _result("crop_health_agent", started, status="skipped", missing=["Active crop cycle"])
    obs = [o for o in ctx.get("observations", []) if o["observation_type"] in {"disease", "pest", "nutrient", "weather_damage"}]
    screenings = [{"observation_id": o["id"], "observed_on": o["observed_on"], **(o.get("ai_screening") or {})}
                  for o in obs if o.get("ai_screening")]
    output = {"recent_issues": obs[:10], "ai_screenings": screenings[:5],
              "summary": f"{len(obs)} recorded issue observations" if obs else "No pest or disease observations recorded"}
    return _result("crop_health_agent", started, status="success", inputs={"observations": len(obs)}, output=output,
                   sources=[{"type": "farmer_record", "description": "Your crop observations"}],
                   missing=[] if obs else ["No recent field observations; record observations for better screening"],
                   limitations=["AI image screenings indicate possible causes only and are not a diagnosis."])


# ── 7. Pest and Disease Risk Agent ───────────────────────────────────────
@_safe("pest_risk_agent")
def pest_risk_agent(state: FarmState, config, started) -> AgentResult:
    ctx = state.get("context", {})
    w = _current_weather(state)
    weather_risk = agro_rules.disease_weather_risk(w["hourly"]) if w else {"status": "unavailable"}
    spray = agro_rules.spraying_window(w["daily"][:5]) if w else []
    pressure = agro_rules.observation_pressure(ctx.get("observations", []), date.today())
    combined = agro_rules.combine_risk(weather_risk.get("level"), pressure["level"] if pressure["recent_count"] else None)
    missing = []
    if not w:
        missing.append("Current weather forecast")
    if not ctx.get("crop_cycle"):
        missing.append("Active crop cycle")
    return _result("pest_risk_agent", started, status="success" if w else "partial",
                   inputs={"weather": bool(w), "observations": pressure["recent_count"]},
                   output={"combined_risk": combined, "weather_conduciveness": weather_risk,
                           "observed_pressure": pressure, "spraying_window": spray},
                   sources=[weather_service.SOURCE, {"type": "farmer_record", "description": "Your pest/disease observations"}],
                   missing=missing, limitations=weather_risk.get("limitations", []) + [
                       "Spraying-window flags use generic wind/rain thresholds; always follow the product label."])


# ── 8. Irrigation Agent ──────────────────────────────────────────────────
@_safe("irrigation_agent")
def irrigation_agent(state: FarmState, config, started) -> AgentResult:
    ctx = state.get("context", {})
    w = _current_weather(state)
    if not w:
        return _result("irrigation_agent", started, status="unavailable", missing=["Current weather forecast"])
    farm = ctx.get("farm") or {}
    last = ctx.get("last_irrigation")
    g = agro_rules.irrigation_guidance(w["daily"], date.fromisoformat(last) if last else None, date.today(),
                                       bool(farm.get("irrigation_available")))
    status = "success" if g.get("status") == "ok" else "unavailable"
    missing = [] if last else ["No irrigation records for this crop"]
    if ctx.get("crop_cycle") and not ctx["crop_cycle"].get("current_stage"):
        missing.append("Current crop stage")
    return _result("irrigation_agent", started, status=status, inputs={"last_irrigation": last}, output=g,
                   sources=[weather_service.SOURCE], missing=missing, limitations=g.get("limitations", []))


# ── 9. Nutrient Management Agent ─────────────────────────────────────────
@_safe("nutrient_management_agent")
def nutrient_agent(state: FarmState, config, started) -> AgentResult:
    rt = runtime.get(config, state)
    ctx = state.get("context", {})
    soil = ctx.get("soil_report")
    cycle = ctx.get("crop_cycle")
    flags = soil_rules.interpret(soil)["flags"] if soil else []
    refs = []
    if cycle:
        with rt.session() as db:
            refs = rag_service.retrieve(db, f"fertilizer nutrient management recommendation {cycle['crop_name']}", k=3,
                                    crop=cycle["crop_name"])
    missing = []
    if not soil:
        missing.append("Soil test report (needed for nutrient recommendations)")
    if not cycle:
        missing.append("Active crop cycle")
    if cycle and not refs:
        missing.append(f"No nutrient-management reference document for {cycle['crop_name']} in the knowledge base")
    return _result("nutrient_management_agent", started, status="success" if soil and cycle else "partial",
                   inputs={"soil_report": bool(soil), "applications": len(ctx.get("fertilizer_applications", []))},
                   output={"soil_nutrient_flags": flags, "applications_so_far": ctx.get("fertilizer_applications", []),
                           "reference_passages": [{"text": r["text"][:600], **r["document"]} for r in refs]},
                   sources=[soil_rules.SOURCE] + [r["document"] for r in refs], missing=missing,
                   limitations=["AgriMind does not compute chemical dosages. Use the dose on your Soil Health Card or "
                                "the cited reference, and consult your local agriculture officer."])


# ── 10. Market Intelligence Agent ────────────────────────────────────────
@_safe("market_intelligence_agent")
def market_agent(state: FarmState, config, started) -> AgentResult:
    rt = runtime.get(config, state)
    ctx = state.get("context", {})
    cycle, farm = ctx.get("crop_cycle"), ctx.get("farm")
    if not cycle or not farm:
        return _result("market_intelligence_agent", started, status="skipped", missing=["Active crop cycle"])
    with rt.session() as db:
        view = market_service.price_view(db, cycle["crop_name"], farm["state"], None)
    if view["status"] == "not_configured":
        return _result("market_intelligence_agent", started, status="unavailable", missing=[view["reason"]])
    recs = view["records"][:15]
    modal = [r["modal_price"] for r in recs if r["modal_price"] is not None]
    output = {"status": view["status"], "records": recs, "reason": view.get("reason"),
              "modal_price_range": [min(modal), max(modal)] if modal else None, "price_unit": "INR/quintal"}
    return _result("market_intelligence_agent", started, status="success" if recs else "partial",
                   inputs={"commodity": cycle["crop_name"], "state": farm["state"]}, output=output,
                   sources=[{"name": view["source"], "retrieved_at": view.get("retrieved_at")}],
                   missing=[] if recs else [f"No official price records found for {cycle['crop_name']} in {farm['state']}"],
                   limitations=["Mandi prices are past wholesale transactions, not a forecast of your selling price."])


# ── 11. Agronomy RAG Agent ───────────────────────────────────────────────
@_safe("agronomy_rag_agent")
def agronomy_rag_agent(state: FarmState, config, started) -> AgentResult:
    rt = runtime.get(config, state)
    req = state.get("request", {})
    cycle = state.get("context", {}).get("crop_cycle")
    q = req.get("question") or (f"{cycle['crop_name']} crop management {cycle.get('current_stage') or ''}" if cycle else "")
    if not q:
        return _result("agronomy_rag_agent", started, status="skipped", missing=["Question or crop"])
    with rt.session() as db:
        hits = rag_service.retrieve(db, q, crop=cycle["crop_name"] if cycle else None)
    if not hits:
        return _result("agronomy_rag_agent", started, status="partial", inputs={"query": q},
                       output={"passages": []}, missing=["No supporting document was found in the knowledge base"])
    return _result("agronomy_rag_agent", started, inputs={"query": q},
                   output={"passages": [{"label": f"S{i + 1}", "text": h["text"], "score": h["score"], **h["document"]}
                                        for i, h in enumerate(hits)]},
                   sources=[h["document"] for h in hits])


# ── 12. Farm Economics Agent ─────────────────────────────────────────────
@_safe("farm_economics_agent")
def economics_agent(state: FarmState, config, started) -> AgentResult:
    rt = runtime.get(config, state)
    cycle_info = state.get("context", {}).get("crop_cycle")
    if not cycle_info:
        return _result("farm_economics_agent", started, status="skipped", missing=["Active crop cycle"])
    with rt.session() as db:
        cycle = db.query(CropCycle).filter_by(id=cycle_info["id"], owner_id=rt.user_id).first()
        econ = cycle_economics(db, cycle)
    return _result("farm_economics_agent", started, status="success" if not econ["missing"] else "partial",
                   inputs={"crop_cycle_id": cycle.id, **econ["counts"]}, output=econ,
                   sources=[{"type": "farmer_record", "description": "Your expenses, harvest and sales records"}],
                   missing=econ["missing"], limitations=["Estimated values are your own estimates and are not actual results."])


# ── 13. Government Scheme Agent ──────────────────────────────────────────
@_safe("government_scheme_agent")
def scheme_agent(state: FarmState, config, started) -> AgentResult:
    rt = runtime.get(config, state)
    req = state.get("request", {})
    farm = state.get("context", {}).get("farm") or {}
    q = f"government scheme subsidy eligibility {req.get('question') or ''} {farm.get('state', '')}"
    with rt.session() as db:
        hits = rag_service.retrieve(db, q, k=4)
    if not hits:
        return _result("government_scheme_agent", started, status="unavailable",
                       missing=["No government scheme documents have been added to the knowledge base"],
                       limitations=["Scheme guidance is provided only from documents installed by the administrator."])
    return _result("government_scheme_agent", started, inputs={"query": q.strip()},
                   output={"passages": [{"text": h["text"][:800], **h["document"]} for h in hits]},
                   sources=[h["document"] for h in hits],
                   limitations=["Eligibility must be confirmed with the official scheme portal or agriculture office."])


# ── 14. Harvest Planning Agent ───────────────────────────────────────────
@_safe("harvest_planning_agent")
def harvest_agent(state: FarmState, config, started) -> AgentResult:
    ctx = state.get("context", {})
    cycle = ctx.get("crop_cycle")
    if not cycle:
        return _result("harvest_planning_agent", started, status="skipped", missing=["Active crop cycle"])
    ref = ctx.get("crop_reference") or {}
    today = date.today()
    out: dict[str, Any] = {"harvest_readiness": cycle.get("harvest_readiness"), "current_stage": cycle.get("current_stage")}
    missing = []
    if cycle.get("expected_harvest_date"):
        out["days_to_expected_harvest"] = (date.fromisoformat(cycle["expected_harvest_date"]) - today).days
    else:
        missing.append("Expected harvest date")
    if cycle.get("days_since_sowing") is not None and ref.get("duration_days_min"):
        out["reference_duration_days"] = [ref.get("duration_days_min"), ref.get("duration_days_max")]
        out["days_since_sowing"] = cycle["days_since_sowing"]
    elif not cycle.get("sowing_date"):
        missing.append("Sowing date")
    w = _current_weather(state)
    if w:
        out["rain_risk_days"] = [{"date": d["date"], "precipitation_probability_max": d["precipitation_probability_max"],
                                  "precipitation_sum": d["precipitation_sum"]}
                                 for d in w["daily"][:7] if (d.get("precipitation_probability_max") or 0) >= 60]
    else:
        missing.append("Current weather forecast")
    sources = [{"type": "farmer_record", "description": "Your crop cycle dates"}]
    if ref.get("source_title"):
        sources.append({"title": ref["source_title"], "url": ref.get("source_url")})
    if w:
        sources.append(weather_service.SOURCE)
    return _result("harvest_planning_agent", started, status="success" if not missing else "partial",
                   inputs={"crop_cycle_id": cycle["id"]}, output=out, sources=sources, missing=missing,
                   limitations=["Harvest timing must be confirmed by field inspection of crop maturity."])


# ── 15. Central Decision Engine ──────────────────────────────────────────
REQUIRED_KEYS = {"agent", "status", "inputs_used", "output", "sources", "timestamp", "missing_information", "errors", "limitations"}


def _recommendations(results: dict[str, AgentResult], ctx: dict) -> tuple[list[dict], list[dict]]:
    recs: list[dict] = []
    conflicts: list[dict] = []
    pest = results.get("pest_risk_agent", {}).get("output", {})
    if pest.get("combined_risk") == "high":
        recs.append({"priority": "high", "category": "pest_disease", "basis": "rule",
                     "title": "High pest/disease risk: inspect the crop within 1-2 days",
                     "detail": "Weather conditions and/or your recent observations indicate high risk. Scout the field and "
                               "consult your KVK/agriculture officer before any chemical treatment.",
                     "evidence": [f"Weather-conducive days: {', '.join(pest.get('weather_conduciveness', {}).get('conducive_days', [])) or 'none'}",
                                  f"Recent observations: {pest.get('observed_pressure', {}).get('recent_count', 0)}"]})
    elif pest.get("combined_risk") == "moderate":
        recs.append({"priority": "medium", "category": "pest_disease", "basis": "rule",
                     "title": "Moderate pest/disease risk: increase field scouting",
                     "detail": "Some days in the forecast favour foliar disease, or minor issues were recorded.",
                     "evidence": pest.get("weather_conduciveness", {}).get("conducive_days", [])})
    unsuitable = [s for s in pest.get("spraying_window", []) if s.get("suitable") is False]
    if unsuitable:
        recs.append({"priority": "medium", "category": "spraying", "basis": "rule",
                     "title": "Avoid spraying on days with high wind or likely rain",
                     "detail": "; ".join(f"{s['date']}: {', '.join(s['reasons'])}" for s in unsuitable[:3]),
                     "evidence": [s["date"] for s in unsuitable]})
    irr = results.get("irrigation_agent", {}).get("output", {})
    if irr.get("status") == "ok":
        recs.append({"priority": "medium" if irr["action"] == "check_and_irrigate_if_dry" else "low",
                     "category": "irrigation", "basis": "rule", "title": "Irrigation guidance", "detail": irr["advice"],
                     "evidence": [f"ET0 {irr['reference_et0_mm']} mm vs rain {irr['forecast_rain_mm']} mm over {irr['horizon_days']} days"]})
        if irr["action"] == "check_and_irrigate_if_dry" and any(s.get("suitable") is False and any("Rain" in r for r in s["reasons"])
                                                               for s in pest.get("spraying_window", [])[:3]):
            conflicts.append({"between": ["irrigation_agent", "pest_risk_agent"],
                              "detail": "Rain deficit over 3 days but a high rain probability on at least one day; check the forecast again before irrigating."})
    soil_out = results.get("soil_intelligence_agent", {}).get("output", {})
    for f in soil_out.get("flags", []):
        recs.append({"priority": "medium", "category": "soil", "basis": "observation",
                     "title": f"Soil test: {f['label']} is {f['status'].replace('_', ' ')}",
                     "detail": "Use the Soil Health Card / laboratory recommendation for corrective doses.",
                     "evidence": [f"Soil report dated {ctx.get('soil_report', {}).get('tested_on')}"]})
    for a in ctx.get("planned_activities", []):
        if a["overdue"]:
            recs.append({"priority": "medium", "category": "activity", "basis": "observation",
                         "title": f"Overdue activity: {a['title']}", "detail": f"Scheduled for {a['scheduled_date']}.",
                         "evidence": [f"Activity #{a['id']}"]})
    harvest = results.get("harvest_planning_agent", {}).get("output", {})
    if harvest.get("rain_risk_days") and (harvest.get("days_to_expected_harvest") is not None and harvest["days_to_expected_harvest"] <= 10):
        recs.append({"priority": "high", "category": "harvest", "basis": "rule",
                     "title": "Rain likely near your expected harvest",
                     "detail": "Plan harvest and drying/storage around these days.",
                     "evidence": [d["date"] for d in harvest["rain_risk_days"]]})
    econ = results.get("farm_economics_agent", {}).get("output", {})
    if econ.get("comparison", {}).get("cost_variance") and econ["comparison"]["cost_variance"] > 0:
        recs.append({"priority": "low", "category": "economics", "basis": "observation",
                     "title": "Actual costs are above your planned budget",
                     "detail": f"Over plan by Rs {econ['comparison']['cost_variance']}.", "evidence": ["Expense records"]})
    order = {"high": 0, "medium": 1, "low": 2}
    recs.sort(key=lambda r: order[r["priority"]])
    return recs, conflicts


def decision_engine(state: FarmState, config: dict | None = None) -> dict:
    started = _now()
    req = state.get("request", {})
    ctx = state.get("context", {})
    results_list = state.get("agent_results", [])
    validation = []
    for r in results_list:
        missing_keys = REQUIRED_KEYS - set(r)
        if missing_keys:
            validation.append({"agent": r.get("agent"), "problem": f"missing keys {sorted(missing_keys)}"})
    results = {r["agent"]: r for r in results_list}
    # Agent names in results are descriptive; map node names too
    alias = {"soil_agent": "soil_intelligence_agent", "nutrient_agent": "nutrient_management_agent",
             "market_agent": "market_intelligence_agent", "economics_agent": "farm_economics_agent",
             "scheme_agent": "government_scheme_agent", "harvest_agent": "harvest_planning_agent"}
    for node, name in alias.items():
        if name in results:
            results[node] = results[name]
    recs, conflicts = _recommendations(results, ctx)
    missing = sorted({m for r in results_list for m in r.get("missing_information", [])})
    sources = []
    seen = set()
    for r in results_list:
        for s in r.get("sources", []):
            key = json.dumps(s, sort_keys=True, default=str)
            if key not in seen:
                seen.add(key)
                sources.append(s)
    report: dict[str, Any] = {
        "generated_at": _now(),
        "mode": req.get("mode", "analysis"),
        "question": req.get("question"),
        "language": req.get("language", "en"),
        "farm": ctx.get("farm"),
        "crop_cycle": ctx.get("crop_cycle"),
        "intents": state.get("intents", []),
        "agents_run": [{"agent": r["agent"], "status": r["status"]} for r in results_list],
        "recommendations": recs,
        "conflicts": conflicts,
        "missing_information": missing,
        "sources": sources,
        "validation_issues": validation,
        "labels": {"rule": "Rule-based result from your data", "observation": "From your records",
                   "estimate": "Estimate", "knowledge": "From a cited document"},
    }
    # Narrative by Groq, strictly from the structured findings.
    findings = {
        "farm": ctx.get("farm"), "crop_cycle": ctx.get("crop_cycle"),
        "agents": [{"agent": r["agent"], "status": r["status"], "output": r["output"],
                    "missing": r["missing_information"], "limitations": r["limitations"]} for r in results_list],
        "recommendations": recs, "conflicts": conflicts,
    }
    passages = results.get("agronomy_rag_agent", {}).get("output", {}).get("passages", [])
    lang = req.get("language", "en")
    system = (
        "You are the explanation layer of AgriMind AI, an agricultural decision-support platform. "
        "You receive verified structured findings produced by specialist agents. Explain them to the farmer. "
        "STRICT RULES: use only numbers and facts present in the findings; never invent measurements, prices, "
        "weather, doses or sources; clearly say when information is missing; distinguish estimates from observations; "
        "do not give chemical dosages; for pests/diseases recommend confirmation by the local KVK/agriculture officer when uncertain. "
        "When citing knowledge passages use their labels like [S1]. " + llm_service.language_instruction(lang)
    )
    if req.get("mode") == "chat":
        history = "\n".join(f"{m['role']}: {m['content'][:500]}" for m in req.get("history", [])[-6:])
        user_msg = ((f"Earlier conversation:\n{history}\n\n" if history else "")
                    + f"Farmer question: {req.get('question')}\n\nFindings (JSON):\n"
                    f"{json.dumps(findings, default=str)[:14000]}\n\nAnswer the question directly in under 250 words.")
    else:
        user_msg = (f"Findings (JSON):\n{json.dumps(findings, default=str)[:14000]}\n\n"
                    "Write a concise farm status summary (under 300 words) with the top priorities first.")
    try:
        r = llm_service.chat([{"role": "system", "content": system}, {"role": "user", "content": user_msg}],
                             max_tokens=900, temperature=0.2)
        report["ai_summary"] = {"status": "ok", "text": r.text, "model": r.model, "provider": "groq",
                                "cited_passages": [p for p in passages if f"[{p['label']}]" in r.text]}
    except llm_service.LLMNotConfigured as exc:
        report["ai_summary"] = {"status": "not_configured", "text": None, "message": str(exc)}
    except llm_service.LLMUnavailable as exc:
        report["ai_summary"] = {"status": "unavailable", "text": None, "message": str(exc)}
    statuses = [r["status"] for r in results_list]
    report["status"] = "completed" if all(s in {"success", "skipped"} for s in statuses) else "completed_with_gaps"
    engine = _result("central_decision_engine", started, status="success",
                     inputs={"agents": len(results_list)},
                     output={"recommendation_count": len(recs), "conflicts": len(conflicts), "ai_summary": report["ai_summary"]["status"]},
                     missing=missing[:20])
    return {"final_report": report, "agent_results": [engine],
            "trace": [{"node": "decision_engine", "status": "success", "at": _now()}]}
