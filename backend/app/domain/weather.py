"""Normalisation of Open-Meteo forecast responses (pure functions, unit-tested)."""
from __future__ import annotations

from collections import defaultdict

CURRENT_VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "rain",
    "wind_speed_10m",
    "wind_direction_10m",
    "weather_code",
]
HOURLY_VARS = ["temperature_2m", "relative_humidity_2m", "precipitation_probability", "precipitation", "wind_speed_10m"]
DAILY_VARS = [
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "precipitation_probability_max",
    "wind_speed_10m_max",
    "et0_fao_evapotranspiration",
]


def build_params(lat: float, lon: float, days: int = 7) -> dict:
    return {
        "latitude": round(lat, 5),
        "longitude": round(lon, 5),
        "current": ",".join(CURRENT_VARS),
        "hourly": ",".join(HOURLY_VARS),
        "daily": ",".join(DAILY_VARS),
        "timezone": "auto",
        "forecast_days": max(1, min(days, 16)),
        "wind_speed_unit": "kmh",
        "precipitation_unit": "mm",
        "temperature_unit": "celsius",
    }


class WeatherPayloadError(ValueError):
    pass


def _col(block: dict, name: str, n: int) -> list:
    values = block.get(name)
    if values is None:
        return [None] * n
    return list(values)


def normalise(payload: dict) -> dict:
    """Convert the raw Open-Meteo response to the structure used by the app and agents."""
    if not isinstance(payload, dict) or "daily" not in payload or "current" not in payload:
        raise WeatherPayloadError("Unexpected weather response format")
    cur = payload.get("current") or {}
    units = payload.get("current_units") or {}
    daily = payload["daily"]
    times = list(daily.get("time") or [])
    n = len(times)
    days = []
    cols = {v: _col(daily, v, n) for v in DAILY_VARS}
    for i, t in enumerate(times):
        days.append({"date": t, **{v: cols[v][i] for v in DAILY_VARS}})

    hourly = payload.get("hourly") or {}
    h_times = list(hourly.get("time") or [])
    hn = len(h_times)
    hcols = {v: _col(hourly, v, hn) for v in HOURLY_VARS}
    hours = [{"time": t, **{v: hcols[v][i] for v in HOURLY_VARS}} for i, t in enumerate(h_times)]

    return {
        "location": {
            "latitude": payload.get("latitude"),
            "longitude": payload.get("longitude"),
            "timezone": payload.get("timezone"),
            "elevation": payload.get("elevation"),
        },
        "current": {
            "observed_at": cur.get("time"),
            "temperature_c": cur.get("temperature_2m"),
            "relative_humidity_pct": cur.get("relative_humidity_2m"),
            "precipitation_mm": cur.get("precipitation"),
            "rain_mm": cur.get("rain"),
            "wind_speed_kmh": cur.get("wind_speed_10m"),
            "wind_direction_deg": cur.get("wind_direction_10m"),
            "weather_code": cur.get("weather_code"),
            "units": units,
        },
        "daily": days,
        "hourly": hours,
    }


def daily_humidity_summary(hours: list[dict]) -> dict[str, dict]:
    """Per-day counts of humid hours (RH >= 90%) with temperatures between 15 and 30 deg C."""
    out: dict[str, dict] = defaultdict(lambda: {"humid_warm_hours": 0, "hours": 0, "max_rh": None})
    for h in hours:
        day = str(h["time"])[:10]
        rec = out[day]
        rec["hours"] += 1
        rh, t = h.get("relative_humidity_2m"), h.get("temperature_2m")
        if rh is not None:
            rec["max_rh"] = rh if rec["max_rh"] is None else max(rec["max_rh"], rh)
        if rh is not None and t is not None and rh >= 90 and 15 <= t <= 30:
            rec["humid_warm_hours"] += 1
    return dict(out)
