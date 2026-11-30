from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")

from tests.conftest import csrf, farmer_payload, register_verify_login

FARM = {"name": "North Plot", "state": "Maharashtra", "district": "Pune", "village": "Baramati",
        "latitude": 18.15, "longitude": 74.58, "area": 2, "area_unit": "acre", "soil_type": "black",
        "irrigation_available": True}


def _farm(c) -> dict:
    r = c.post("/api/farms", json=FARM, headers=csrf(c))
    assert r.status_code == 201, r.text
    return r.json()


def _cycle(c, farm_id) -> dict:
    r = c.post("/api/crop-cycles", json={"farm_id": farm_id, "crop_name": "Onion", "season": "rabi", "season_year": 2026,
                                         "area": 2, "area_unit": "acre", "growth_stages": ["Seedling", "Bulb formation", "Maturity"],
                                         "estimated_yield": 100, "estimated_yield_unit": "quintal",
                                         "expected_price_per_unit": 1500, "expected_price_unit": "quintal"},
               headers=csrf(c))
    assert r.status_code == 201, r.text
    return r.json()


def test_empty_workspace(app_client):
    register_verify_login(app_client, "farmer", farmer_payload())
    assert app_client.get("/api/farms").json() == []
    d = app_client.get("/api/dashboard/farmer").json()
    assert d["farms"] == [] and d["active_crops"] == [] and d["open_season_actual_expenses"] is None


def test_farm_crud_and_isolation(app_client, new_client):
    register_verify_login(app_client, "farmer", farmer_payload())
    farm = _farm(app_client)
    r = app_client.put(f"/api/farms/{farm['id']}", json={"name": "North Plot A"}, headers=csrf(app_client))
    assert r.json()["name"] == "North Plot A"
    other = new_client()
    register_verify_login(other, "farmer", farmer_payload(email="farmer.two@example.org"))
    assert other.get(f"/api/farms/{farm['id']}").status_code == 404
    assert other.put(f"/api/farms/{farm['id']}", json={"name": "hijack"}, headers=csrf(other)).status_code == 404
    assert other.get("/api/farms").json() == []
    r = other.post("/api/crop-cycles", json={"farm_id": farm["id"], "crop_name": "X", "area": 1, "area_unit": "acre"}, headers=csrf(other))
    assert r.status_code == 404
    r = app_client.request("DELETE", f"/api/farms/{farm['id']}", headers=csrf(app_client))
    assert r.status_code == 200 and r.json()["message"] == "Farm deleted."


def test_crop_lifecycle_records_and_closure(app_client, new_client):
    c = app_client
    register_verify_login(c, "farmer", farmer_payload())
    farm = _farm(c)
    cycle = _cycle(c, farm["id"])
    cid = cycle["id"]
    assert cycle["status"] == "planned"
    # harvest before sowing is rejected
    assert c.post("/api/harvests", json={"crop_cycle_id": cid, "harvested_on": "2026-03-01", "quantity": 1, "unit": "quintal"},
                  headers=csrf(c)).status_code == 422
    r = c.put(f"/api/crop-cycles/{cid}", json={"sowing_date": "2025-11-20", "planting_method": "transplanting"}, headers=csrf(c))
    assert r.json()["status"] == "active"
    r = c.post(f"/api/crop-cycles/{cid}/stage", json={"stage": "Bulb formation", "observed_on": "2026-01-15"}, headers=csrf(c))
    assert r.json()["current_stage"] == "Bulb formation" and len(r.json()["stage_events"]) == 1
    # soil
    r = c.post("/api/soil-reports", json={"farm_id": farm["id"], "tested_on": "2025-10-01", "ph": 7.9, "nitrogen_kg_ha": 210}, headers=csrf(c))
    assert r.status_code == 201
    statuses = {x["parameter"]: x["status"] for x in r.json()["interpretation"]["results"]}
    assert statuses["nitrogen_kg_ha"] == "low" and statuses["phosphorus_kg_ha"] == "Not provided"
    # irrigation with cost creates linked expense
    r = c.post("/api/irrigation", json={"crop_cycle_id": cid, "irrigated_on": "2025-12-01", "method": "drip", "cost": 500}, headers=csrf(c))
    assert r.status_code == 201 and r.json()["expense_id"]
    # inventory purchase and fertilizer application
    item = c.post("/api/inventory/items", json={"farm_id": farm["id"], "name": "10:26:26", "category": "fertilizer", "unit": "kg"},
                  headers=csrf(c)).json()
    assert c.post("/api/inventory/purchases", json={"input_item_id": item["id"], "crop_cycle_id": cid, "purchased_on": "2025-11-15",
                                                     "quantity": 100, "total_cost": 3000}, headers=csrf(c)).status_code == 201
    r = c.post("/api/fertilizer-applications", json={"crop_cycle_id": cid, "input_item_id": item["id"], "product_name": "10:26:26",
                                                     "quantity": 150, "unit": "kg", "applied_on": "2025-12-05"}, headers=csrf(c))
    assert r.status_code == 409  # more than in inventory
    r = c.post("/api/fertilizer-applications", json={"crop_cycle_id": cid, "input_item_id": item["id"], "product_name": "10:26:26",
                                                     "quantity": 50, "unit": "kg", "applied_on": "2025-12-05"}, headers=csrf(c))
    assert r.status_code == 201
    assert c.get("/api/inventory/items").json()[0]["quantity_on_hand"] == 50
    # expenses (manual, planned and actual)
    for body in ({"kind": "actual", "category": "labour", "description": "Transplanting labour", "amount": 6000},
                 {"kind": "planned", "category": "labour", "description": "Planned labour", "amount": 5000}):
        assert c.post("/api/expenses", json={"farm_id": farm["id"], "crop_cycle_id": cid, "incurred_on": "2025-11-21", **body},
                      headers=csrf(c)).status_code == 201
    # observation + activity
    assert c.post("/api/observations", json={"crop_cycle_id": cid, "observed_on": "2026-01-20", "observation_type": "pest",
                                             "pest_or_disease_name": "Thrips", "severity": "moderate", "affected_area_pct": 10},
                  headers=csrf(c)).status_code == 201
    assert c.post("/api/activities", json={"farm_id": farm["id"], "crop_cycle_id": cid, "activity_type": "inspection",
                                           "title": "Check thrips", "scheduled_date": "2026-01-25"}, headers=csrf(c)).status_code == 201
    # harvest, loss, off-platform sale
    r = c.post("/api/harvests", json={"crop_cycle_id": cid, "harvested_on": "2026-03-10", "quantity": 80, "unit": "quintal",
                                      "labour_cost": 4000}, headers=csrf(c))
    assert r.status_code == 201
    assert c.post("/api/storage-records", json={"crop_cycle_id": cid, "record_type": "loss", "recorded_on": "2026-03-20",
                                                "quantity": 5, "unit": "quintal"}, headers=csrf(c)).status_code == 201
    assert c.post("/api/sales", json={"crop_cycle_id": cid, "sold_on": "2026-03-25", "quantity": 100, "unit": "quintal",
                                      "price_per_unit": 1500}, headers=csrf(c)).status_code == 409  # exceeds available
    assert c.post("/api/sales", json={"crop_cycle_id": cid, "sold_on": "2026-03-25", "quantity": 75, "unit": "quintal",
                                      "price_per_unit": 1600}, headers=csrf(c)).status_code == 201
    econ = c.get(f"/api/crop-cycles/{cid}/economics").json()
    a = econ["actual"]
    assert a["total_cost"] == 500 + 3000 + 6000 + 4000
    assert a["gross_revenue"] == 75 * 1600
    assert a["net_profit"] == 120000 - 13500
    assert a["break_even_price"] == 180.0
    assert econ["estimated"]["planned_cost"] == 5000
    # isolation: another farmer cannot see these records
    other = new_client()
    register_verify_login(other, "farmer", farmer_payload(email="farmer.two@example.org"))
    assert other.get(f"/api/crop-cycles/{cid}").status_code == 404
    assert other.get("/api/expenses").json() == []
    assert other.get(f"/api/crop-cycles/{cid}/economics").status_code == 404
    # closure
    r = c.post(f"/api/crop-cycles/{cid}/close", json={"closure_notes": "Good season"}, headers=csrf(c))
    assert r.status_code == 200 and r.json()["report"]["actual"]["net_profit"] == 106500
    assert c.post("/api/expenses", json={"farm_id": farm["id"], "crop_cycle_id": cid, "kind": "actual", "category": "other",
                                         "description": "late", "amount": 1, "incurred_on": "2026-04-01"}, headers=csrf(c)).status_code == 409
    assert c.get(f"/api/crop-cycles/{cid}").json()["status"] == "closed"
    # the next cycle is independent
    nxt = _cycle(c, farm["id"])
    assert nxt["id"] != cid and nxt["status"] == "planned"


def test_weather_unavailable_without_coordinates_and_on_failure(app_client, monkeypatch):
    register_verify_login(app_client, "farmer", farmer_payload())
    r = app_client.post("/api/farms", json={**FARM, "latitude": None, "longitude": None}, headers=csrf(app_client))
    fid = r.json()["id"]
    w = app_client.get(f"/api/weather/current?farm_id={fid}").json()
    assert w["status"] == "unavailable" and "coordinates" in w["reason"]
    farm = _farm(app_client)
    from app.services import weather_service

    def boom(lat, lon):
        raise RuntimeError("network down")

    monkeypatch.setattr(weather_service, "_fetch", boom)
    w = app_client.get(f"/api/weather/current?farm_id={farm['id']}").json()
    assert w["status"] == "unavailable" and "current" not in w  # nothing fabricated
