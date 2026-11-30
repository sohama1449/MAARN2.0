"""Deterministic agronomic rules used by the AI agents.

These are transparent, general heuristics. Every result carries its basis and
limitations so the decision engine and the UI never present them as diagnoses.
"""
from __future__ import annotations

from datetime import date

from app.domain.weather import daily_humidity_summary

SEVERITY_SCORE = {"none": 0, "low": 1, "moderate": 2, "high": 3, "severe": 4}


def disease_weather_risk(hours: list[dict], humid_hours_threshold: int = 10) -> dict:
    """General weather conduciveness for fungal/bacterial foliar disease.

    Heuristic: prolonged high humidity (RH >= 90%, a common proxy for leaf wetness)
    at moderate temperatures favours many foliar pathogens. Not crop- or
    pathogen-specific.
    """
    if not hours:
        return {"status": "unavailable", "reason": "No hourly forecast available"}
    summary = daily_humidity_summary(hours)
    conducive_days = [d for d, r in sorted(summary.items()) if r["humid_warm_hours"] >= humid_hours_threshold]
    n = len(conducive_days)
    level = "low" if n == 0 else "moderate" if n <= 2 else "high"
    return {
        "status": "ok",
        "level": level,
        "conducive_days": conducive_days,
        "per_day": summary,
        "basis": f"Days with >= {humid_hours_threshold} forecast hours of RH >= 90% at 15-30 deg C",
        "limitations": [
            "General weather heuristic; not a crop- or pathogen-specific disease model.",
            "Relative humidity is used as a proxy for leaf wetness; no leaf-wetness sensor data is used.",
        ],
    }


def spraying_window(days: list[dict], wind_limit_kmh: float = 15.0, rain_prob_limit: float = 60.0) -> list[dict]:
    """Flag days that are unsuitable for spraying because of wind or likely rain."""
    out = []
    for d in days:
        reasons = []
        wind = d.get("wind_speed_10m_max")
        prob = d.get("precipitation_probability_max")
        if wind is not None and wind > wind_limit_kmh:
            reasons.append(f"Maximum wind {wind} km/h exceeds {wind_limit_kmh} km/h (drift risk)")
        if prob is not None and prob >= rain_prob_limit:
            reasons.append(f"Rain probability {prob}% (wash-off risk)")
        if wind is None and prob is None:
            out.append({"date": d.get("date"), "suitable": None, "reasons": ["Wind and rain forecast not available"]})
        else:
            out.append({"date": d.get("date"), "suitable": not reasons, "reasons": reasons})
    return out


def observation_pressure(observations: list[dict], today: date, window_days: int = 21) -> dict:
    """Summarise recent farmer-recorded pest/disease observations."""
    recent = []
    for o in observations:
        od = o.get("observed_on")
        if isinstance(od, str):
            od = date.fromisoformat(od)
        if od is None or (today - od).days > window_days:
            continue
        if o.get("observation_type") not in {"pest", "disease"}:
            continue
        recent.append(o)
    max_sev = max((SEVERITY_SCORE.get(o.get("severity") or "none", 0) for o in recent), default=0)
    level = "none" if not recent else "low" if max_sev <= 1 else "moderate" if max_sev == 2 else "high"
    return {
        "recent_count": len(recent),
        "level": level,
        "items": [
            {
                "observed_on": str(o.get("observed_on")),
                "type": o.get("observation_type"),
                "name": o.get("pest_or_disease_name"),
                "severity": o.get("severity"),
                "affected_area_pct": o.get("affected_area_pct"),
            }
            for o in recent
        ],
    }


def combine_risk(weather_level: str | None, observed_level: str | None) -> str:
    order = ["none", "low", "moderate", "high"]
    lv = [lv for lv in (weather_level, observed_level) if lv in order]
    if not lv:
        return "unknown"
    return max(lv, key=order.index)


def irrigation_guidance(
    days: list[dict],
    last_irrigation: date | None,
    today: date,
    irrigation_available: bool,
    horizon_days: int = 3,
) -> dict:
    """Compare forecast rainfall with FAO-56 reference evapotranspiration (ET0).

    ET0 is for a reference grass surface; actual crop water use is Kc x ET0 and Kc
    depends on crop and stage. Soil moisture is NOT measured.
    """
    window = days[:horizon_days]
    et0_vals = [d.get("et0_fao_evapotranspiration") for d in window]
    rain_vals = [d.get("precipitation_sum") for d in window]
    if not window or any(v is None for v in et0_vals) or any(v is None for v in rain_vals):
        return {"status": "unavailable", "reason": "Forecast ET0 or rainfall not available"}
    et0 = round(sum(et0_vals), 2)
    rain = round(sum(rain_vals), 2)
    deficit = round(max(0.0, et0 - rain), 2)
    days_since = (today - last_irrigation).days if last_irrigation else None
    if rain >= et0:
        advice = "Forecast rainfall over the next days is at least the reference evapotranspiration. Consider postponing irrigation and check field moisture by hand before irrigating."
        action = "consider_postponing"
    else:
        advice = (
            f"Forecast rainfall is {deficit} mm below reference evapotranspiration over {len(window)} days. "
            "Check field moisture; irrigate according to crop stage if the soil is drying."
        )
        action = "check_and_irrigate_if_dry"
    if not irrigation_available:
        advice += " This farm is recorded as having no irrigation source."
    return {
        "status": "ok",
        "horizon_days": len(window),
        "reference_et0_mm": et0,
        "forecast_rain_mm": rain,
        "reference_deficit_mm": deficit,
        "days_since_last_irrigation": days_since,
        "action": action,
        "advice": advice,
        "limitations": [
            "Uses FAO-56 reference evapotranspiration (ET0) from Open-Meteo; crop coefficient (Kc) is not applied.",
            "Soil moisture is not measured by AgriMind AI.",
        ],
    }
