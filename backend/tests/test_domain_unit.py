"""Pure unit tests for framework-free domain logic (no database, no network)."""
from __future__ import annotations

import io
from datetime import date

import numpy as np
import pytest
from PIL import Image

from app.domain import agro_rules, economics, marketplace, rag_core, soil, units, validators, weather
from app.domain.enums import OrderStatus
from app.domain.image_checks import ImageValidationError, quality_report, sanitize_image, validate_image


# ── Units ────────────────────────────────────────────────────────────────
def test_unit_conversions():
    assert units.convert_mass(2, "quintal", "kg") == 200
    assert units.convert_mass(1500, "kg", "tonne") == 1.5
    assert round(units.to_hectares(1, "acre"), 5) == 0.40469
    assert round(units.to_acres(40, "guntha"), 6) == 1.0
    assert units.price_in_unit(2500, "quintal", "kg") == 25
    with pytest.raises(units.UnitError):
        units.convert_mass(1, "kg", "dozen")


# ── Economics ────────────────────────────────────────────────────────────
def test_economics_full_cycle():
    data = economics.EconomicsInput(
        area=2,
        area_unit="acre",
        expenses=[
            economics.ExpenseLine("seed", 4000),
            economics.ExpenseLine("fertilizer", 6000),
            economics.ExpenseLine("labour", 10000),
            economics.ExpenseLine("transport", 2000),
            economics.ExpenseLine("seed", 5000, kind="planned"),
            economics.ExpenseLine("labour", 12000, kind="planned"),
        ],
        sales=[economics.SaleLine(20, "quintal", 2000), economics.SaleLine(500, "kg", 21)],
        harvests=[economics.HarvestLine(26, "quintal")],
        estimated_yield=24,
        estimated_yield_unit="quintal",
        expected_price_per_unit=2100,
        expected_price_unit="quintal",
    )
    r = economics.calculate(data)
    a = r["actual"]
    assert a["total_cost"] == 22000
    assert a["gross_revenue"] == 20 * 2000 + 500 * 21  # 50500
    assert a["sold_quantity"] == 25
    assert a["net_profit"] == 28500
    assert a["profit_per_acre"] == 14250
    assert a["break_even_price"] == 880  # 22000 / 25 quintal
    assert a["cost_by_bucket"]["input"] == 10000
    e = r["estimated"]
    assert e["planned_cost"] == 17000
    assert e["expected_revenue"] == 24 * 2100
    assert r["comparison"]["cost_variance"] == 5000
    assert r["comparison"]["yield_variance"] == 2


def test_economics_missing_values_are_not_invented():
    r = economics.calculate(economics.EconomicsInput(area=None, area_unit=None))
    assert r["actual"]["gross_revenue"] is None
    assert r["actual"]["net_profit"] is None
    assert r["actual"]["break_even_price"] is None
    assert r["actual"]["profit_per_acre"] is None
    assert r["estimated"]["expected_revenue"] is None
    assert len(r["missing"]) >= 3


def test_simple_calculator_zero_denominator():
    r = economics.simple_calculator([100, 200], 0, 50, 0)
    assert r["break_even_price"] is None
    assert r["profit_per_acre"] is None
    assert r["net_profit"] == -300


# ── Soil ─────────────────────────────────────────────────────────────────
def test_soil_interpretation_thresholds():
    r = soil.interpret({"ph": 8.1, "nitrogen_kg_ha": 250, "phosphorus_kg_ha": 18, "potassium_kg_ha": 300,
                        "organic_carbon_pct": 0.4, "ec_ds_m": 0.6})
    status = {x["parameter"]: x["status"] for x in r["results"]}
    assert status == {"ph": "alkaline", "nitrogen_kg_ha": "low", "phosphorus_kg_ha": "medium",
                      "potassium_kg_ha": "high", "organic_carbon_pct": "low", "ec_ds_m": "normal"}
    assert r["source"]["url"].startswith("https://")


def test_soil_missing_reported_not_fabricated():
    r = soil.interpret({"ph": 6.8})
    statuses = {x["parameter"]: x["status"] for x in r["results"]}
    assert statuses["nitrogen_kg_ha"] == "Not provided"
    assert "Available nitrogen (kg/ha)" in r["missing"]


def test_soil_validation_and_crop_range():
    with pytest.raises(soil.SoilValidationError):
        soil.interpret({"ph": 15})
    r = soil.interpret({"ph": 5.2}, crop_ph_range=(6.0, 7.5))
    assert r["crop_ph_check"]["within_range"] is False


# ── Validators ───────────────────────────────────────────────────────────
def test_gstin_checksum():
    body = "27AAPFU0939F1Z"
    valid = body + validators.gstin_check_char(body)
    assert validators.is_valid_gstin(valid)
    wrong = body + ("A" if valid[-1] != "A" else "B")
    assert not validators.is_valid_gstin(wrong)
    assert not validators.is_valid_gstin("not-a-gstin")


def test_mobile_and_password_policy():
    assert validators.normalize_mobile("+91 98765-43210") == "9876543210"
    with pytest.raises(ValueError):
        validators.normalize_mobile("12345")
    assert validators.password_problems("Str0ng!Passw0rd") == []
    assert validators.password_problems("short")
    assert "Do not include your email name in the password." in validators.password_problems(
        "Ramesh#2026Farm", email="ramesh@example.com"
    )


# ── Marketplace state machine and ledger ─────────────────────────────────
def test_order_transitions_roles():
    marketplace.check_order_transition("pending_confirmation", "confirmed", "farmer")
    with pytest.raises(marketplace.TransitionError):
        marketplace.check_order_transition("pending_confirmation", "confirmed", "buyer")
    with pytest.raises(marketplace.TransitionError):
        marketplace.check_order_transition("pending_confirmation", "dispatched", "farmer")
    with pytest.raises(marketplace.TransitionError):
        marketplace.check_order_transition("completed", "cancelled", "admin")
    assert set(marketplace.allowed_order_actions("dispatched", "buyer")) == {"delivered", "disputed"}


def test_ledger_prevents_overselling_and_tracks_flow():
    led = marketplace.ListingLedger(total=10)
    led.reserve(6)
    with pytest.raises(marketplace.TransitionError):
        led.reserve(5)
    marketplace.apply_order_ledger(led, OrderStatus.PREPARING, OrderStatus.DISPATCHED, 6)
    assert (led.reserved, led.dispatched) == (0, 6)
    marketplace.apply_order_ledger(led, OrderStatus.DELIVERED, OrderStatus.COMPLETED, 6)
    assert led.sold == 6 and led.remaining == 4
    led.reserve(4)
    marketplace.apply_order_ledger(led, OrderStatus.CONFIRMED, OrderStatus.CANCELLED, 4)
    assert led.remaining == 4
    with pytest.raises(marketplace.TransitionError):
        led.set_total(5)
    led.set_total(8)
    assert led.remaining == 2


def test_enquiry_transitions():
    marketplace.check_enquiry_transition("open", "negotiating", "buyer")
    with pytest.raises(marketplace.TransitionError):
        marketplace.check_enquiry_transition("rejected", "accepted", "farmer")
    with pytest.raises(marketplace.TransitionError):
        marketplace.check_enquiry_transition("open", "rejected", "buyer")


def test_cycle_available_quantity():
    assert marketplace.cycle_available_quantity(30, 2, 5, 10) == 13


# ── Weather + agronomic rules ────────────────────────────────────────────
def _payload():
    hours = [f"2026-12-0{d}T{h:02d}:00" for d in (1, 2) for h in range(24)]
    rh = [95] * 24 + [60] * 24
    temp = [22] * 48
    return {
        "latitude": 18.52, "longitude": 73.85, "timezone": "Asia/Kolkata",
        "current_units": {"temperature_2m": "°C"},
        "current": {"time": "2026-12-01T10:00", "temperature_2m": 24.1, "relative_humidity_2m": 70,
                    "precipitation": 0, "rain": 0, "wind_speed_10m": 8, "wind_direction_10m": 90, "weather_code": 1},
        "hourly": {"time": hours, "temperature_2m": temp, "relative_humidity_2m": rh,
                   "precipitation_probability": [10] * 48, "precipitation": [0] * 48, "wind_speed_10m": [5] * 48},
        "daily": {"time": ["2026-12-01", "2026-12-02", "2026-12-03"],
                  "temperature_2m_max": [30, 31, 29], "temperature_2m_min": [18, 17, 19],
                  "precipitation_sum": [0.0, 2.0, 10.0], "precipitation_probability_max": [10, 70, 90],
                  "wind_speed_10m_max": [10, 20, 12], "et0_fao_evapotranspiration": [4.0, 4.5, 3.5]},
    }


def test_weather_normalise_and_rules():
    w = weather.normalise(_payload())
    assert w["current"]["temperature_c"] == 24.1
    assert len(w["daily"]) == 3 and w["daily"][1]["precipitation_sum"] == 2.0
    risk = agro_rules.disease_weather_risk(w["hourly"])
    assert risk["conducive_days"] == ["2026-12-01"] and risk["level"] == "moderate"
    spray = agro_rules.spraying_window(w["daily"])
    assert [s["suitable"] for s in spray] == [True, False, False]
    irr = agro_rules.irrigation_guidance(w["daily"], date(2026, 11, 28), date(2026, 12, 1), True)
    assert irr["reference_et0_mm"] == 12.0 and irr["forecast_rain_mm"] == 12.0
    assert irr["action"] == "consider_postponing" and irr["days_since_last_irrigation"] == 3
    with pytest.raises(weather.WeatherPayloadError):
        weather.normalise({"nope": 1})


def test_irrigation_unavailable_when_data_missing():
    r = agro_rules.irrigation_guidance([{"date": "x", "et0_fao_evapotranspiration": None, "precipitation_sum": 1}],
                                       None, date(2026, 12, 1), True)
    assert r["status"] == "unavailable"


def test_observation_pressure_and_combine():
    obs = [
        {"observed_on": "2026-11-25", "observation_type": "pest", "severity": "high", "pest_or_disease_name": "aphids"},
        {"observed_on": "2026-09-01", "observation_type": "pest", "severity": "severe"},
        {"observed_on": "2026-11-29", "observation_type": "general", "severity": "high"},
    ]
    p = agro_rules.observation_pressure(obs, date(2026, 12, 1))
    assert p["recent_count"] == 1 and p["level"] == "high"
    assert agro_rules.combine_risk("moderate", "high") == "high"
    assert agro_rules.combine_risk(None, None) == "unknown"


# ── RAG core ─────────────────────────────────────────────────────────────
def test_rag_chunk_embed_retrieve():
    text = (
        "Wheat sowing guidance. Timely sowing of wheat in November gives better tillering.\n\n"
        "Irrigation at crown root initiation stage is critical for wheat yield.\n\n"
        + ("Filler paragraph about unrelated machinery maintenance and tractor servicing. " * 30)
        + "\n\nCotton pink bollworm can be monitored with pheromone traps placed in the field."
    )
    pages = rag_core.extract_text(text.encode(), "text/plain")
    chunks = rag_core.chunk_pages(pages, max_chars=400, overlap=80)
    assert len(chunks) >= 3
    emb = rag_core.HashingEmbedder()
    matrix = emb.embed([c.text for c in chunks])
    q = emb.embed(["when to irrigate wheat crown root"])
    hits = rag_core.top_k(rag_core.similarity(q, matrix), 2, 0.05)
    assert hits and "crown root" in chunks[hits[0][0]].text
    q2 = emb.embed(["pink bollworm pheromone trap"])
    hits2 = rag_core.top_k(rag_core.similarity(q2, matrix), 1, 0.05)
    assert "bollworm" in chunks[hits2[0][0]].text
    none = rag_core.top_k(rag_core.similarity(emb.embed(["quantum chromodynamics"]), matrix), 3, 0.05)
    assert none == []


def test_rag_rejects_empty_and_unsupported():
    with pytest.raises(rag_core.ExtractionError):
        rag_core.extract_text(b"tiny", "text/plain")
    with pytest.raises(rag_core.ExtractionError):
        rag_core.extract_text(b"x" * 100, "application/zip")
    with pytest.raises(rag_core.ExtractionError):
        rag_core.extract_text(b"%PDF-1.4 garbage" * 10, "application/pdf")


def test_chunking_terminates_on_long_unbroken_text():
    chunks = rag_core.chunk_pages([rag_core.Page(1, "a" * 5000)], max_chars=900, overlap=150)
    assert len(chunks) >= 5


# ── Images ───────────────────────────────────────────────────────────────
def _jpeg(size=(640, 480), color=(40, 140, 40)) -> bytes:
    img = Image.new("RGB", size, color)
    rng = np.random.default_rng(0)
    arr = np.array(img)
    arr[::4, ::4] = rng.integers(0, 255, arr[::4, ::4].shape)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG")
    return buf.getvalue()


def test_image_validation_and_sanitising():
    data = _jpeg()
    mime, size = validate_image(data, 8 * 1024 * 1024)
    assert mime == "image/jpeg" and size == (640, 480)
    clean = sanitize_image(data)
    assert clean[:2] == b"\xff\xd8"
    q = quality_report(clean)
    assert "not a disease classification" in q["note"]
    with pytest.raises(ImageValidationError):
        validate_image(b"<?php echo 1; ?>", 1024 * 1024)
    with pytest.raises(ImageValidationError):
        validate_image(data, 100)
