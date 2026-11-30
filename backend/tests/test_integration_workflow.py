"""End-to-end farmer -> buyer -> admin -> order -> profitability workflow (spec section 17)."""
from __future__ import annotations

import io

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")

from tests.conftest import buyer_payload, csrf, farmer_payload, make_admin, register_verify_login


def _sample_weather():
    hours = [f"2026-12-0{d}T{h:02d}:00" for d in (1, 2, 3) for h in range(24)]
    return {
        "latitude": 18.15, "longitude": 74.58, "timezone": "Asia/Kolkata", "current_units": {},
        "current": {"time": "2026-12-01T10:00", "temperature_2m": 26.0, "relative_humidity_2m": 60, "precipitation": 0,
                    "rain": 0, "wind_speed_10m": 6, "wind_direction_10m": 90, "weather_code": 1},
        "hourly": {"time": hours, "temperature_2m": [22] * 72, "relative_humidity_2m": [95] * 30 + [60] * 42,
                   "precipitation_probability": [10] * 72, "precipitation": [0] * 72, "wind_speed_10m": [5] * 72},
        "daily": {"time": ["2026-12-01", "2026-12-02", "2026-12-03"], "temperature_2m_max": [30, 31, 29],
                  "temperature_2m_min": [16, 17, 15], "precipitation_sum": [0, 0, 0],
                  "precipitation_probability_max": [5, 10, 70], "wind_speed_10m_max": [8, 9, 20],
                  "et0_fao_evapotranspiration": [4.1, 4.3, 4.0]},
    }


def test_full_platform_workflow(app_client, new_client, monkeypatch):
    from app.services import weather_service

    monkeypatch.setattr(weather_service, "_fetch", lambda lat, lon: _sample_weather())
    f = app_client
    # 1-3 farmer registers, verifies, logs in
    register_verify_login(f, "farmer", farmer_payload())
    # 4 farm
    farm = f.post("/api/farms", json={"name": "River Plot", "state": "Maharashtra", "district": "Pune", "village": "Baramati",
                                      "latitude": 18.15, "longitude": 74.58, "area": 3, "area_unit": "acre"}, headers=csrf(f)).json()
    # 5 crop cycle
    cycle = f.post("/api/crop-cycles", json={"farm_id": farm["id"], "crop_name": "Onion", "area": 3, "area_unit": "acre",
                                             "season": "rabi", "season_year": 2026}, headers=csrf(f)).json()
    cid = cycle["id"]
    f.put(f"/api/crop-cycles/{cid}", json={"sowing_date": "2025-11-01"}, headers=csrf(f))
    # 6 soil
    f.post("/api/soil-reports", json={"farm_id": farm["id"], "tested_on": "2025-10-10", "ph": 7.2, "nitrogen_kg_ha": 300,
                                      "phosphorus_kg_ha": 8, "potassium_kg_ha": 310, "organic_carbon_pct": 0.45}, headers=csrf(f))
    # 7 activities
    f.post("/api/activities", json={"farm_id": farm["id"], "crop_cycle_id": cid, "activity_type": "irrigation",
                                    "title": "Irrigate", "scheduled_date": "2025-11-05", "status": "done"}, headers=csrf(f))
    # 8 AI analysis (LangGraph executes; Groq not configured -> explicit status, no fabricated text)
    pytest.importorskip("langgraph")
    r = f.post("/api/analysis/run", json={"farm_id": farm["id"], "crop_cycle_id": cid}, headers=csrf(f))
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["report"]["workflow"]["engine"] == "langgraph.StateGraph"
    nodes = [t["node"] for t in rep["report"]["workflow"]["trace"]]
    assert nodes[0] == "intent_router" and "weather_agent" in nodes and nodes[-1] == "decision_engine"
    agents = {e["agent"]: e for e in rep["executions"]}
    for name in ("soil_intelligence_agent", "pest_risk_agent", "irrigation_agent", "farm_economics_agent"):
        assert name in agents
        for key in ("status", "inputs_used", "output", "sources", "missing_information", "errors", "limitations"):
            assert key in agents[name]
    assert rep["report"]["ai_summary"]["status"] == "not_configured" and rep["report"]["ai_summary"]["text"] is None
    assert any(rec["category"] == "soil" for rec in rep["report"]["recommendations"])
    assert f.get("/api/analysis/history").json()[0]["id"] == rep["id"]
    # 9 observation, 10 expenses, 11 harvest
    f.post("/api/observations", json={"crop_cycle_id": cid, "observed_on": "2026-01-10", "observation_type": "disease",
                                      "symptoms": "purple blotches", "severity": "low"}, headers=csrf(f))
    f.post("/api/expenses", json={"farm_id": farm["id"], "crop_cycle_id": cid, "category": "seed", "description": "Seed",
                                  "amount": 9000, "incurred_on": "2025-10-30"}, headers=csrf(f))
    f.post("/api/harvests", json={"crop_cycle_id": cid, "harvested_on": "2026-03-01", "quantity": 50, "unit": "quintal",
                                  "quality_grade": "A"}, headers=csrf(f))
    # 12 publish produce (overselling prevented)
    over = f.post("/api/marketplace/listings", json={"crop_cycle_id": cid, "title": "Red onion", "quantity_total": 60,
                                                     "unit": "quintal", "expected_price": 1800, "price_unit": "quintal"}, headers=csrf(f))
    assert over.status_code == 409
    listing = f.post("/api/marketplace/listings", json={"crop_cycle_id": cid, "title": "Red onion grade A", "quantity_total": 40,
                                                        "unit": "quintal", "expected_price": 1800, "price_unit": "quintal",
                                                        "quality_grade": "A"}, headers=csrf(f)).json()
    assert listing["quantity_remaining"] == 40
    # 13-14 buyer registers and verifies email
    b = new_client()
    register_verify_login(b, "buyer", buyer_payload())
    # unverified buyer can browse but not enquire
    assert b.get("/api/marketplace/listings").json()["total"] == 1
    r = b.post("/api/marketplace/enquiries", json={"listing_id": listing["id"], "quantity_requested": 10, "message": "Interested"},
               headers=csrf(b))
    assert r.status_code == 403
    # 15 buyer submits business verification with a document
    up = b.post("/api/files", data={"purpose": "buyer_verification"},
                files={"file": ("reg.pdf", io.BytesIO(b"%PDF-1.4\n" + _minimal_pdf_body()), "application/pdf")}, headers=csrf(b))
    assert up.status_code == 201, up.text
    v = b.post("/api/buyer/verification", json={"business_address": "Market Yard, Pune 411037",
                                                "business_registration_number": "APMC-PUNE-1234",
                                                "document_file_ids": [up.json()["id"]]}, headers=csrf(b))
    assert v.status_code == 201
    # 16 admin approves
    a = new_client()
    make_admin(a)
    pending = a.get("/api/admin/buyers/pending").json()
    assert len(pending) == 1 and pending[0]["documents"]
    assert a.get(pending[0]["documents"][0]["url"]).status_code == 200  # admin can review the document
    assert f.get(pending[0]["documents"][0]["url"]).status_code == 404  # farmer cannot
    assert a.post(f"/api/admin/buyers/{pending[0]['id']}/approve", json={"reason": "Registration verified"}, headers=csrf(a)).status_code == 200
    assert b.get("/api/buyer/profile").json()["profile"]["verification_status"] == "approved"
    # 17 discovery with filters
    res = b.get("/api/marketplace/listings?commodity=onion&district=pune&max_price_per_quintal=2000").json()
    assert res["total"] == 1
    assert b.get("/api/marketplace/listings?max_price_per_quintal=1000").json()["total"] == 0
    assert b.post(f"/api/marketplace/listings/{listing['id']}/save", headers=csrf(b)).status_code == 200
    # 18 enquiry
    enq = b.post("/api/marketplace/enquiries", json={"listing_id": listing["id"], "quantity_requested": 30,
                                                     "message": "Need 30 quintal for Mumbai"}, headers=csrf(b)).json()
    # 19 farmer responds, negotiation
    f.post(f"/api/marketplace/enquiries/{enq['id']}/messages", json={"body": "Available, can deliver"}, headers=csrf(f))
    o1 = b.post("/api/marketplace/offers", json={"enquiry_id": enq["id"], "quantity": 30, "price_per_unit": 1600,
                                                 "price_unit": "quintal"}, headers=csrf(b)).json()
    assert b.post(f"/api/marketplace/offers/{o1['id']}/respond", json={"action": "accept"}, headers=csrf(b)).status_code == 403
    o2 = f.post("/api/marketplace/offers", json={"enquiry_id": enq["id"], "quantity": 30, "price_per_unit": 1700,
                                                 "price_unit": "quintal"}, headers=csrf(f)).json()
    assert o2["parent_offer_id"] == o1["id"]
    assert b.post(f"/api/marketplace/offers/{o2['id']}/respond", json={"action": "accept"}, headers=csrf(b)).status_code == 200
    # 20 order lifecycle
    order = b.post("/api/marketplace/orders", json={"offer_id": o2["id"], "delivery_address": "Vashi APMC, Navi Mumbai"},
                   headers=csrf(b)).json()
    assert order["status"] == "pending_confirmation" and order["total_amount"] == 51000
    assert "mobile" not in order["counterparty"]  # contacts hidden until confirmation
    assert f.get(f"/api/marketplace/listings/{listing['id']}").json()["quantity_reserved"] == 30
    # invalid transitions rejected
    assert b.patch(f"/api/marketplace/orders/{order['id']}", json={"status": "confirmed"}, headers=csrf(b)).status_code == 409
    assert f.patch(f"/api/marketplace/orders/{order['id']}", json={"status": "dispatched"}, headers=csrf(f)).status_code == 409
    for status, client in (("confirmed", f), ("preparing", f), ("dispatched", f), ("delivered", b), ("completed", b)):
        r = client.patch(f"/api/marketplace/orders/{order['id']}", json={"status": status}, headers=csrf(client))
        assert r.status_code == 200, (status, r.text)
    final = b.get(f"/api/marketplace/orders/{order['id']}").json()
    assert final["status"] == "completed" and final["payment_status"] == "not_tracked"
    assert [e["to_status"] for e in final["events"]][-1] == "completed"
    lst = f.get(f"/api/marketplace/listings/{listing['id']}").json()
    assert lst["quantity_sold"] == 30 and lst["quantity_remaining"] == 10
    # a third party cannot see the order
    other = new_client()
    register_verify_login(other, "buyer", buyer_payload(email="buyer.two@example.org"))
    assert other.get(f"/api/marketplace/orders/{order['id']}").status_code == 404
    assert other.get(f"/api/marketplace/enquiries/{enq['id']}").status_code == 404
    # 21 profitability uses the completed Digital Mandi sale
    econ = f.get(f"/api/crop-cycles/{cid}/economics").json()
    assert econ["actual"]["gross_revenue"] == 51000 and econ["actual"]["net_profit"] == 42000
    notes = f.get("/api/notifications").json()
    assert any("enquiry" in n["title"].lower() for n in notes)


def _minimal_pdf_body() -> bytes:
    """Build a tiny valid single-page PDF body (header added by caller)."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>"]
    out = b""
    offsets = []
    base = len(b"%PDF-1.4\n")
    for i, o in enumerate(objs, 1):
        offsets.append(base + len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = base + len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out
