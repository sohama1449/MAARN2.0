from __future__ import annotations

import io

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("langgraph")

from tests.conftest import csrf, farmer_payload, make_admin, register_verify_login

KB_TEXT = (
    "Onion cultivation practices. Published guidance for rabi onion.\n\n"
    "Thrips are the major pest of onion; monitor leaves for silvery streaks and use blue sticky traps for monitoring.\n\n"
    "Purple blotch disease causes small water-soaked lesions that turn purple; it is favoured by high humidity.\n\n"
    "Irrigate onion at 7 to 10 day intervals depending on soil type; stop irrigation 10-15 days before harvest."
)


def _farmer_with_cycle(c):
    register_verify_login(c, "farmer", farmer_payload())
    farm = c.post("/api/farms", json={"name": "P1", "state": "Maharashtra", "district": "Nashik", "village": "Lasalgaon",
                                      "area": 1, "area_unit": "hectare"}, headers=csrf(c)).json()
    cycle = c.post("/api/crop-cycles", json={"farm_id": farm["id"], "crop_name": "Onion", "area": 1, "area_unit": "hectare"},
                   headers=csrf(c)).json()
    return farm, cycle


def test_graph_structure_uses_stategraph_with_conditional_edges():
    from app.agents.graph import build_graph, compiled_graph

    g = build_graph()
    assert "decision_engine" in g.nodes and "intent_router" in g.nodes and len(g.nodes) >= 15
    mermaid = compiled_graph().get_graph().draw_mermaid()
    assert "dispatch" in mermaid and "weather_agent" in mermaid


def test_intent_routing_keywords_multilingual():
    from app.agents.nodes import classify_keywords

    assert "market" in classify_keywords("What is the onion price in Lasalgaon mandi?")
    assert "irrigation" in classify_keywords("कांद्याला पाणी कधी द्यावे?")
    assert "pest_risk" in classify_keywords("मेरी फसल में कीट लगे हैं")


def test_chat_routes_to_specialists_and_reports_unconfigured_ai(app_client):
    farm, cycle = _farmer_with_cycle(app_client)
    r = app_client.post("/api/chat/message", json={"message": "What does my expense and profit look like?",
                                                   "farm_id": farm["id"], "crop_cycle_id": cycle["id"]}, headers=csrf(app_client))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["routed_agents"] == ["economics_agent"]
    assert body["ai_status"] == "not_configured" and body["answer"] is None
    hist = app_client.get(f"/api/chat/history?conversation_id={body['conversation_id']}").json()
    assert [m["role"] for m in hist] == ["user"]  # no fabricated assistant reply stored


def test_chat_with_groq_configured_uses_groq(app_client, monkeypatch):
    from app.core.config import get_settings
    from app.services import llm_service

    farm, cycle = _farmer_with_cycle(app_client)
    s = get_settings()
    monkeypatch.setattr(s, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(s, "GROQ_MODEL", "test-model")
    calls = []

    def fake_post(payload):
        calls.append(payload)
        return llm_service.LLMResult(text="Your recorded costs are shown above. [S1]", model="test-model", latency_ms=5)

    monkeypatch.setattr(llm_service, "_post", fake_post)
    r = app_client.post("/api/chat/message", json={"message": "What is my profit so far?", "crop_cycle_id": cycle["id"]},
                        headers=csrf(app_client))
    body = r.json()
    assert body["ai_status"] == "ok" and body["answer"].startswith("Your recorded costs")
    assert calls and calls[-1]["model"] == "test-model"
    assert "STRICT RULES" in calls[-1]["messages"][0]["content"]


def test_groq_failure_is_reported_not_substituted(app_client, monkeypatch):
    from app.core.config import get_settings
    from app.services import llm_service

    farm, cycle = _farmer_with_cycle(app_client)
    s = get_settings()
    monkeypatch.setattr(s, "GROQ_API_KEY", "k")
    monkeypatch.setattr(s, "GROQ_MODEL", "m")

    def down(payload):
        raise llm_service.LLMUnavailable("The AI service (Groq) could not be reached. Please retry.")

    monkeypatch.setattr(llm_service, "_post", down)
    body = app_client.post("/api/chat/message", json={"message": "profit?", "crop_cycle_id": cycle["id"]},
                           headers=csrf(app_client)).json()
    assert body["ai_status"] == "unavailable" and body["answer"] is None


def test_rag_ingest_retrieve_and_citations(app_client, new_client, monkeypatch):
    a = new_client()
    make_admin(a)
    r = a.post("/api/knowledge/documents", data={"title": "Onion production guide", "publisher": "Test Extension Unit",
                                                 "crops": "Onion", "topics": "pest,irrigation"},
               files={"file": ("onion.txt", io.BytesIO(KB_TEXT.encode()), "text/plain")}, headers=csrf(a))
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "ready" and r.json()["chunk_count"] >= 1
    dup = a.post("/api/knowledge/documents", data={"title": "dup", "publisher": "x"},
                 files={"file": ("onion.txt", io.BytesIO(KB_TEXT.encode()), "text/plain")}, headers=csrf(a))
    assert dup.status_code == 409
    from app.core.database import SessionLocal
    from app.services import rag_service

    db = SessionLocal()
    try:
        hits = rag_service.retrieve(db, "how to monitor thrips in onion")
        assert hits and hits[0]["document"]["title"] == "Onion production guide"
        assert rag_service.retrieve(db, "semiconductor lithography wafer yields") == []
    finally:
        db.close()
    _farmer_with_cycle(app_client)
    nos = app_client.post("/api/knowledge/ask", json={"question": "semiconductor lithography wafer"}, headers=csrf(app_client)).json()
    assert nos["status"] == "no_sources"
    ans = app_client.post("/api/knowledge/ask", json={"question": "thrips monitoring onion"}, headers=csrf(app_client)).json()
    assert ans["status"] == "not_configured" and ans["passages"]  # retrieval works; no fabricated answer


def test_crop_health_without_vision_model(app_client):
    from PIL import Image

    farm, cycle = _farmer_with_cycle(app_client)
    buf = io.BytesIO()
    Image.new("RGB", (400, 400), (30, 120, 30)).save(buf, format="JPEG")
    r = app_client.post("/api/crop-health/analyse", data={"crop_cycle_id": str(cycle["id"])},
                        files={"image": ("leaf.jpg", buf.getvalue(), "image/jpeg")}, headers=csrf(app_client))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["screening"]["status"] == "not_configured"
    assert body["image"]["quality"]["note"].startswith("These are photo-quality checks only")
    bad = app_client.post("/api/crop-health/analyse", data={"crop_cycle_id": str(cycle["id"])},
                          files={"image": ("x.jpg", b"not an image at all", "image/jpeg")}, headers=csrf(app_client))
    assert bad.status_code == 415


def test_market_prices_not_configured(app_client):
    _farmer_with_cycle(app_client)
    r = app_client.get("/api/market/prices?commodity=Onion").json()
    assert r["status"] == "not_configured" and r["records"] == []
