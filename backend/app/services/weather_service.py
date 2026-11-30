"""Open-Meteo weather retrieval with clearly-labelled fallback to the last successful
retrieval. Weather values are never generated."""
from __future__ import annotations

import logging
from datetime import timedelta

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import aware, utcnow
from app.domain.weather import WeatherPayloadError, build_params, normalise
from app.models import Farm, WeatherSnapshot

log = logging.getLogger("agrimind.weather")
SOURCE = {"name": "Open-Meteo Forecast API", "url": "https://open-meteo.com/", "license": "CC BY 4.0"}


def _fetch(lat: float, lon: float) -> dict:
    s = get_settings()
    with httpx.Client(timeout=s.WEATHER_TIMEOUT_SECONDS) as client:
        resp = client.get(s.OPEN_METEO_BASE_URL, params=build_params(lat, lon))
    if resp.status_code != 200:
        raise RuntimeError(f"Open-Meteo returned HTTP {resp.status_code}")
    return resp.json()


def farm_weather(db: Session, farm: Farm, force_refresh: bool = False) -> dict:
    """Return {"status": "current"|"historical"|"unavailable", ...}."""
    if farm.latitude is None or farm.longitude is None:
        return {
            "status": "unavailable",
            "reason": "Farm coordinates are not recorded. Add latitude and longitude to the farm to get weather.",
            "source": SOURCE,
            "farm_id": farm.id,
        }
    snap = db.query(WeatherSnapshot).filter_by(farm_id=farm.id).first()
    s = get_settings()
    now = utcnow()
    same_place = snap is not None and abs(snap.latitude - farm.latitude) < 1e-6 and abs(snap.longitude - farm.longitude) < 1e-6
    if (
        snap is not None and same_place and not force_refresh
        and now - aware(snap.retrieved_at) < timedelta(minutes=s.WEATHER_CACHE_MINUTES)
    ):
        return {"status": "current", "cached": True, "retrieved_at": aware(snap.retrieved_at).isoformat(),
                "data": snap.payload, "source": SOURCE, "farm_id": farm.id}
    try:
        data = normalise(_fetch(farm.latitude, farm.longitude))
    except (httpx.HTTPError, RuntimeError, WeatherPayloadError, ValueError) as exc:
        log.warning("Weather retrieval failed for farm %s: %s", farm.id, exc)
        result = {
            "status": "unavailable",
            "reason": f"Weather service unavailable: {exc.__class__.__name__}",
            "source": SOURCE,
            "farm_id": farm.id,
            "retry": True,
        }
        if snap is not None and same_place:
            result["last_successful"] = {
                "status": "historical",
                "retrieved_at": aware(snap.retrieved_at).isoformat(),
                "data": snap.payload,
                "note": "This is previously retrieved data, not current weather.",
            }
        return result
    if snap is None:
        snap = WeatherSnapshot(farm_id=farm.id, latitude=farm.latitude, longitude=farm.longitude, payload=data, retrieved_at=now)
        db.add(snap)
    else:
        snap.latitude, snap.longitude, snap.payload, snap.retrieved_at = farm.latitude, farm.longitude, data, now
    db.commit()
    return {"status": "current", "cached": False, "retrieved_at": now.isoformat(), "data": data, "source": SOURCE,
            "farm_id": farm.id}


def probe() -> dict:
    try:
        normalise(_fetch(18.52, 73.86))
        return {"status": "ok"}
    except Exception as exc:  # pragma: no cover - network dependent
        return {"status": "error", "error": exc.__class__.__name__}
