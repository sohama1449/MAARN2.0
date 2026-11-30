"""AI analysis, chat assistant, crop-health screening, weather, market, economics and knowledge base."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_user, get_owned, require_admin, require_farmer
from app.core.rate_limit import rate_limit
from app.domain import economics as econ_rules
from app.domain.image_checks import ImageValidationError, quality_report, sanitize_image, validate_image
from app.models import (
    AnalysisReport,
    ChatConversation,
    ChatMessage,
    CropCycle,
    CropObservation,
    Farm,
    KnowledgeDocument,
    ProfitabilityReport,
    User,
)
from app.schemas.common import LANGUAGES, Message
from app.services import llm_service, market_service, rag_service, storage_service, weather_service
from app.services.analysis_service import report_out, run_analysis
from app.services.audit import audit
from app.services.farm_service import cycle_economics, owned_cycle, owned_farm

log = logging.getLogger("agrimind.ai")
router = APIRouter(tags=["ai"])


class AnalysisRequest(BaseModel):
    farm_id: int | None = None
    crop_cycle_id: int | None = None
    question: str | None = Field(default=None, max_length=2000)
    language: str = "en"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = None
    farm_id: int | None = None
    crop_cycle_id: int | None = None
    language: str | None = None


def _lang(v: str | None, user: User) -> str:
    lang = v or user.preferred_language or "en"
    if lang not in LANGUAGES:
        raise HTTPException(status_code=422, detail="Language must be en, mr or hi")
    return lang


@router.get("/ai/status", response_model=dict)
def ai_status(_: User = Depends(get_current_user)):
    return {"groq": llm_service.status(), "knowledge_documents_ready": None}


# ── Farm analysis (LangGraph) ────────────────────────────────────────────
@router.post("/analysis/run", response_model=dict, dependencies=[Depends(rate_limit("analysis", 20, 3600))])
def analysis_run(body: AnalysisRequest, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    if body.farm_id:
        owned_farm(db, body.farm_id, user.id)
    if body.crop_cycle_id:
        owned_cycle(db, body.crop_cycle_id, user.id)
    report = run_analysis(db, user, mode="analysis", question=body.question, language=_lang(body.language, user),
                          farm_id=body.farm_id, crop_cycle_id=body.crop_cycle_id)
    return report_out(report)


@router.get("/analysis/history", response_model=list[dict])
def analysis_history(farm_id: int | None = None, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    q = db.query(AnalysisReport).filter(AnalysisReport.owner_id == user.id, AnalysisReport.report_type.in_(["farm_analysis", "crop_health"]))
    if farm_id:
        q = q.filter(AnalysisReport.farm_id == farm_id)
    return [
        {"id": r.id, "report_type": r.report_type, "status": r.status, "farm_id": r.farm_id, "crop_cycle_id": r.crop_cycle_id,
         "created_at": r.created_at, "recommendations": len((r.final_report or {}).get("recommendations", [])),
         "ai_summary_status": ((r.final_report or {}).get("ai_summary") or {}).get("status")}
        for r in q.order_by(AnalysisReport.created_at.desc()).limit(100).all()
    ]


@router.get("/analysis/graph", response_model=dict)
def analysis_graph(_: User = Depends(get_current_user)):
    from app.agents.graph import mermaid

    return {"mermaid": mermaid()}


@router.get("/analysis/{report_id}", response_model=dict)
def analysis_get(report_id: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    return report_out(get_owned(db, AnalysisReport, report_id, user.id))


# ── Chat assistant ───────────────────────────────────────────────────────
@router.post("/chat/message", response_model=dict, dependencies=[Depends(rate_limit("chat", 60, 3600))])
def chat_message(body: ChatRequest, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    lang = _lang(body.language, user)
    if body.conversation_id:
        conv = get_owned(db, ChatConversation, body.conversation_id, user.id)
    else:
        if body.farm_id:
            owned_farm(db, body.farm_id, user.id)
        conv = ChatConversation(owner_id=user.id, farm_id=body.farm_id, title=body.message[:80], language=lang)
        db.add(conv)
        db.flush()
    if body.crop_cycle_id:
        owned_cycle(db, body.crop_cycle_id, user.id)
    history = [{"role": m.role, "content": m.content} for m in conv.messages[-6:]]
    db.add(ChatMessage(conversation_id=conv.id, role="user", content=body.message))
    db.commit()
    report = run_analysis(db, user, mode="chat", question=body.message, language=lang,
                          farm_id=body.farm_id or conv.farm_id, crop_cycle_id=body.crop_cycle_id, history=history)
    summary = (report.final_report or {}).get("ai_summary") or {}
    assistant = None
    if summary.get("status") == "ok":
        assistant = ChatMessage(conversation_id=conv.id, role="assistant", content=summary["text"],
                                meta={"report_id": report.id, "sources": report.final_report.get("sources", [])[:10],
                                      "agents": report.routed_agents})
        db.add(assistant)
        db.commit()
    return {
        "conversation_id": conv.id,
        "ai_status": summary.get("status"),
        "message": summary.get("message"),
        "answer": summary.get("text"),
        "report_id": report.id,
        "routed_agents": report.routed_agents,
        "sources": report.final_report.get("sources", []),
        "missing_information": report.final_report.get("missing_information", []),
        "recommendations": report.final_report.get("recommendations", []),
    }


@router.get("/chat/history", response_model=list[dict])
def chat_history(conversation_id: int | None = None, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    if conversation_id:
        conv = get_owned(db, ChatConversation, conversation_id, user.id)
        return [{"id": m.id, "role": m.role, "content": m.content, "meta": m.meta, "created_at": m.created_at} for m in conv.messages]
    convs = db.query(ChatConversation).filter_by(owner_id=user.id).order_by(ChatConversation.updated_at.desc()).limit(50).all()
    return [{"id": c.id, "title": c.title, "language": c.language, "created_at": c.created_at, "updated_at": c.updated_at,
             "messages": len(c.messages)} for c in convs]


@router.delete("/chat/{conversation_id}", response_model=Message)
def chat_delete(conversation_id: int, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    db.delete(get_owned(db, ChatConversation, conversation_id, user.id))
    db.commit()
    return Message(message="Conversation deleted")


# ── Crop health screening ────────────────────────────────────────────────
SCREENING_SCHEMA = (
    'Return JSON: {"observed_symptoms": [string], "possible_causes": [{"name": string, "likelihood": "low|medium|high", '
    '"reasoning": string}], "uncertainty": "low|medium|high", "image_limitations": [string], '
    '"suggested_next_steps": [string], "expert_consultation": string}'
)


@router.post("/crop-health/analyse", response_model=dict, dependencies=[Depends(rate_limit("crop_health", 30, 3600))])
async def crop_health_analyse(
    crop_cycle_id: int = Form(...),
    symptoms: str | None = Form(default=None, max_length=2000),
    observation_id: int | None = Form(default=None),
    language: str | None = Form(default=None),
    image: UploadFile | None = File(default=None),
    user: User = Depends(require_farmer),
    db: Session = Depends(get_db),
):
    cycle = owned_cycle(db, crop_cycle_id, user.id)
    lang = _lang(language, user)
    obs = get_owned(db, CropObservation, observation_id, user.id) if observation_id else None
    if not image and not (symptoms and symptoms.strip()):
        raise HTTPException(status_code=422, detail="Upload a photo or describe the symptoms.")
    result: dict = {"crop": cycle.crop_name, "stage": cycle.current_stage, "image": None, "screening": None}
    image_bytes = None
    if image is not None:
        data = await storage_service.read_limited(image, get_settings().MAX_IMAGE_UPLOAD_MB * 1024 * 1024)
        try:
            validate_image(data, get_settings().MAX_IMAGE_UPLOAD_MB * 1024 * 1024)
            image_bytes = sanitize_image(data)
            quality = quality_report(image_bytes)
        except ImageValidationError as exc:
            raise HTTPException(status_code=415, detail=str(exc))
        stored = storage_service.save_file(db, user.id, "crop_image", cycle.id, image.filename or "crop.jpg", image_bytes, "image/jpeg",
                                           meta={"quality": quality})
        result["image"] = {"file_id": stored.id, "quality": quality}
        if obs is not None:
            obs.image_file_ids = [*(obs.image_file_ids or []), stored.id]
    refs = rag_service.retrieve(db, f"{cycle.crop_name} {symptoms or 'disease symptoms'}", k=3, crop=cycle.crop_name)
    context = (f"Crop: {cycle.crop_name}" + (f" ({cycle.variety_name})" if cycle.variety_name else "")
               + f". Stage: {cycle.current_stage or 'not recorded'}. Farmer-described symptoms: {symptoms or 'none provided'}.")
    ref_text = "\n".join(f"[S{i + 1}] {r['document']['title']}: {r['text'][:500]}" for i, r in enumerate(refs))
    instructions = (
        "You are a plant-health SCREENING assistant, not a diagnostician. Describe only what is visible or described. "
        "List possible causes with likelihood and reasoning; state uncertainty honestly; if the image is unclear say so. "
        "Never prescribe chemical names or doses. Recommend confirmation by a KVK / plant-protection officer when "
        "uncertainty is medium or high. " + llm_service.language_instruction(lang) + " " + SCREENING_SCHEMA
    )
    method = None
    try:
        if image_bytes is not None and llm_service.status()["vision_configured"]:
            r = llm_service.vision(f"{instructions}\n\n{context}\n\nReference passages:\n{ref_text or 'none'}", image_bytes)
            method = "groq_vision"
        elif symptoms and symptoms.strip():
            r = llm_service.chat([{"role": "system", "content": instructions},
                                  {"role": "user", "content": f"{context}\n\nReference passages:\n{ref_text or 'none'}"}],
                                 json_mode=True, max_tokens=900)
            method = "groq_text_from_symptoms"
        else:
            raise llm_service.LLMNotConfigured(
                "Image screening is unavailable because no Groq vision model is configured. "
                "Describe the symptoms in text to get a text-based screening.")
        screening = r.json()
        screening["model"] = r.model
        screening["method"] = method
        result["screening"] = {"status": "ok", **screening}
    except llm_service.LLMNotConfigured as exc:
        result["screening"] = {"status": "not_configured", "message": str(exc)}
    except llm_service.LLMUnavailable as exc:
        result["screening"] = {"status": "unavailable", "message": str(exc)}
    result["reference_sources"] = [r["document"] for r in refs]
    result["disclaimer"] = ("This is an AI-assisted screening of possible causes, not a confirmed diagnosis. "
                            "Confirm with your local Krishi Vigyan Kendra or plant-protection officer before treatment.")
    report = AnalysisReport(owner_id=user.id, farm_id=cycle.farm_id, crop_cycle_id=cycle.id, report_type="crop_health",
                            question=symptoms, language=lang, status=result["screening"]["status"],
                            routed_agents=["crop_health_agent"], final_report=result)
    db.add(report)
    if obs is not None and result["screening"]["status"] == "ok":
        obs.ai_screening = {k: result["screening"].get(k) for k in
                            ("possible_causes", "uncertainty", "suggested_next_steps", "method", "model")}
    db.commit()
    result["report_id"] = report.id
    return result


# ── Weather ──────────────────────────────────────────────────────────────
@router.get("/weather/current", response_model=dict)
def weather_current(farm_id: int, refresh: bool = False, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    w = weather_service.farm_weather(db, owned_farm(db, farm_id, user.id), force_refresh=refresh)
    if w["status"] == "current":
        return {**{k: v for k, v in w.items() if k != "data"}, "current": w["data"]["current"], "location": w["data"]["location"]}
    return w


@router.get("/weather/forecast", response_model=dict)
def weather_forecast(farm_id: int, refresh: bool = False, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    w = weather_service.farm_weather(db, owned_farm(db, farm_id, user.id), force_refresh=refresh)
    if w["status"] == "current":
        from app.domain import agro_rules

        d = w["data"]
        return {**{k: v for k, v in w.items() if k != "data"}, "daily": d["daily"], "hourly": d["hourly"][:72],
                "spraying_window": agro_rules.spraying_window(d["daily"]),
                "disease_weather_risk": agro_rules.disease_weather_risk(d["hourly"])}
    return w


# ── Market prices ────────────────────────────────────────────────────────
@router.get("/market/prices", response_model=dict)
def market_prices(commodity: str = Query(min_length=2, max_length=80), state: str | None = Query(default=None, max_length=80),
                  district: str | None = Query(default=None, max_length=80), refresh: bool = True,
                  _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return market_service.price_view(db, commodity, state, district, refresh=refresh)


@router.get("/market/compare", response_model=dict)
def market_compare(commodity: str = Query(min_length=2, max_length=80), state: str | None = Query(default=None, max_length=80),
                   _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Latest modal price per market for a commodity (from official records only)."""
    view = market_service.price_view(db, commodity, state, None, refresh=True)
    latest: dict[str, dict] = {}
    for r in view["records"]:
        if r["market"] not in latest:
            latest[r["market"]] = r
    markets = sorted(latest.values(), key=lambda r: (r["modal_price"] is None, -(r["modal_price"] or 0)))
    return {**{k: v for k, v in view.items() if k != "records"}, "markets": markets}


# ── Economics ────────────────────────────────────────────────────────────
class CalcRequest(BaseModel):
    crop_cycle_id: int | None = None
    expenses: list[float] = Field(default_factory=list, max_length=500)
    sale_quantity: float | None = Field(default=None, ge=0)
    sale_price: float | None = Field(default=None, ge=0)
    area_acres: float | None = Field(default=None, gt=0)
    unit: str = Field(default="quintal", pattern="^(kg|quintal|tonne)$")
    save: bool = False


@router.post("/economics/calculate", response_model=dict)
def economics_calculate(body: CalcRequest, user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    if body.crop_cycle_id:
        cycle = owned_cycle(db, body.crop_cycle_id, user.id)
        result = cycle_economics(db, cycle, body.unit)
        rtype = "crop_snapshot"
    else:
        result = {"calculator": econ_rules.simple_calculator(body.expenses, body.sale_quantity, body.sale_price, body.area_acres),
                  "label": "What-if calculation from values you entered; not saved as financial records."}
        cycle = None
        rtype = "calculator"
    if body.save:
        rep = ProfitabilityReport(owner_id=user.id, crop_cycle_id=cycle.id if cycle else None,
                                  farm_id=cycle.farm_id if cycle else None, report_type=rtype, data=result)
        db.add(rep)
        db.commit()
        result["saved_report_id"] = rep.id
    return result


@router.get("/economics/history", response_model=list[dict])
def economics_history(user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    reps = db.query(ProfitabilityReport).filter_by(owner_id=user.id).order_by(ProfitabilityReport.created_at.desc()).limit(100).all()
    return [{"id": r.id, "report_type": r.report_type, "crop_cycle_id": r.crop_cycle_id, "farm_id": r.farm_id,
             "created_at": r.created_at, "data": r.data} for r in reps]


@router.get("/economics/summary", response_model=dict)
def economics_summary(user: User = Depends(require_farmer), db: Session = Depends(get_db)):
    """Crop-wise, farm-wise and season comparisons computed from records."""
    cycles = db.query(CropCycle).filter_by(owner_id=user.id).order_by(CropCycle.created_at).all()
    crop_rows = []
    for c in cycles:
        e = cycle_economics(db, c)
        crop_rows.append({"crop_cycle_id": c.id, "crop_name": c.crop_name, "farm_id": c.farm_id, "season": c.season,
                          "season_year": c.season_year, "status": c.status, **{k: e["actual"][k] for k in
                          ("total_cost", "gross_revenue", "net_profit", "profit_per_acre", "break_even_price")},
                          "expected_revenue": e["estimated"]["expected_revenue"], "planned_cost": e["estimated"]["planned_cost"]})
    farms: dict[int, dict] = {}
    seasons: dict[str, dict] = {}
    for r in crop_rows:
        f = farms.setdefault(r["farm_id"], {"farm_id": r["farm_id"], "total_cost": 0.0, "gross_revenue": 0.0, "cycles": 0, "cycles_with_sales": 0})
        f["total_cost"] += r["total_cost"] or 0
        f["cycles"] += 1
        if r["gross_revenue"] is not None:
            f["gross_revenue"] += r["gross_revenue"]
            f["cycles_with_sales"] += 1
        key = f"{r['season'] or 'unspecified'} {r['season_year'] or ''}".strip()
        s = seasons.setdefault(key, {"season": key, "total_cost": 0.0, "gross_revenue": 0.0, "cycles": 0})
        s["total_cost"] += r["total_cost"] or 0
        s["gross_revenue"] += r["gross_revenue"] or 0
        s["cycles"] += 1
    names = {f.id: f.name for f in db.query(Farm).filter_by(owner_id=user.id).all()}
    for f in farms.values():
        f["farm_name"] = names.get(f["farm_id"])
        f["net_profit"] = round(f["gross_revenue"] - f["total_cost"], 2) if f["cycles_with_sales"] else None
    for s in seasons.values():
        s["net_profit"] = round(s["gross_revenue"] - s["total_cost"], 2)
    return {"crops": crop_rows, "farms": list(farms.values()), "seasons": list(seasons.values()),
            "note": "Net profit is shown only where actual sales are recorded."}


# ── Knowledge base (admin manages; everyone can query) ───────────────────
@router.get("/knowledge/documents", response_model=list[dict])
def knowledge_list(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    docs = db.query(KnowledgeDocument).order_by(KnowledgeDocument.created_at.desc()).all()
    return [{"id": d.id, "title": d.title, "publisher": d.publisher, "source_url": d.source_url, "published_year": d.published_year,
             "language": d.language, "crops": d.crops, "topics": d.topics, "status": d.status, "error": d.error,
             "chunk_count": d.chunk_count, "created_at": d.created_at} for d in docs]


@router.post("/knowledge/documents", response_model=dict, status_code=201)
async def knowledge_upload(
    request: Request,
    title: str = Form(min_length=3, max_length=255),
    publisher: str = Form(min_length=2, max_length=200),
    source_url: str | None = Form(default=None, max_length=500),
    published_year: int | None = Form(default=None, ge=1950, le=2100),
    language: str = Form(default="en"),
    crops: str = Form(default=""),
    topics: str = Form(default=""),
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if language not in LANGUAGES:
        raise HTTPException(status_code=422, detail="Language must be en, mr or hi")
    data = await storage_service.read_limited(file, get_settings().MAX_DOCUMENT_UPLOAD_MB * 1024 * 1024)
    prepared, ctype = storage_service.validate_and_prepare(data, "knowledge_document", file.filename or "doc")
    stored = storage_service.save_file(db, admin.id, "knowledge_document", None, file.filename or "doc", prepared, ctype)
    try:
        doc = rag_service.ingest(db, data=prepared, content_type=ctype, title=title, publisher=publisher, source_url=source_url,
                                 published_year=published_year, language=language,
                                 crops=[c.strip() for c in crops.split(",") if c.strip()],
                                 topics=[t.strip() for t in topics.split(",") if t.strip()],
                                 file_id=stored.id, uploaded_by_id=admin.id)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc))
    stored.related_id = doc.id
    audit(db, "admin.knowledge_upload", admin.id, "knowledge_document", doc.id, request)
    db.commit()
    return {"id": doc.id, "status": doc.status, "chunk_count": doc.chunk_count, "error": doc.error}


@router.post("/knowledge/documents/{doc_id}/toggle", response_model=dict)
def knowledge_toggle(doc_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    d = db.get(KnowledgeDocument, doc_id)
    if d is None or d.status not in {"ready", "disabled"}:
        raise HTTPException(status_code=404, detail="Document not found")
    d.status = "disabled" if d.status == "ready" else "ready"
    db.commit()
    rag_service._invalidate()
    return {"id": d.id, "status": d.status}


@router.delete("/knowledge/documents/{doc_id}", response_model=Message)
def knowledge_delete(doc_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    d = db.get(KnowledgeDocument, doc_id)
    if d is None:
        raise HTTPException(status_code=404, detail="Document not found")
    db.delete(d)
    audit(db, "admin.knowledge_delete", admin.id, "knowledge_document", doc_id, request)
    db.commit()
    rag_service._invalidate()
    return Message(message="Document removed from the knowledge base")


class KnowledgeQuery(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    language: str | None = None
    crop: str | None = Field(default=None, max_length=80)


@router.post("/knowledge/ask", response_model=dict, dependencies=[Depends(rate_limit("rag", 60, 3600))])
def knowledge_ask(body: KnowledgeQuery, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return rag_service.answer(db, body.question, _lang(body.language, user), body.crop)
    except llm_service.LLMNotConfigured as exc:
        hits = rag_service.retrieve(db, body.question, crop=body.crop)
        return {"status": "not_configured", "message": str(exc), "answer": None,
                "passages": [{"text": h["text"], **h["document"]} for h in hits]}
    except llm_service.LLMUnavailable as exc:
        return {"status": "unavailable", "message": str(exc), "answer": None, "citations": []}
