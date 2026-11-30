"""Official mandi prices from data.gov.in (AGMARKNET daily price resource).

Requires DATA_GOV_IN_API_KEY. Retrieved records are cached in ``market_prices``
with their retrieval time. Prices are never generated or estimated.
"""
from __future__ import annotations

import logging
from datetime import date, datetime

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import aware, utcnow
from app.models import MarketPrice

log = logging.getLogger("agrimind.market")
SOURCE_NAME = "data.gov.in / AGMARKNET"


class MarketNotConfigured(RuntimeError):
    pass


class MarketUnavailable(RuntimeError):
    pass


def _parse_date(v: str | None) -> date | None:
    if not v:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(v.strip()[:19], fmt).date()
        except ValueError:
            continue
    return None


def _num(v) -> float | None:
    try:
        return None if v in (None, "", "NA") else float(v)
    except (TypeError, ValueError):
        return None


def parse_records(records: list[dict]) -> list[dict]:
    out = []
    for raw in records:
        r = {str(k).lower(): v for k, v in raw.items()}
        d = _parse_date(r.get("arrival_date"))
        if d is None or not r.get("market") or not r.get("commodity"):
            continue
        out.append({
            "state": r.get("state"), "district": r.get("district"), "market": r.get("market"),
            "commodity": r.get("commodity"), "variety": r.get("variety"), "grade": r.get("grade"),
            "arrival_date": d, "min_price": _num(r.get("min_price")), "max_price": _num(r.get("max_price")),
            "modal_price": _num(r.get("modal_price")),
        })
    return out


def fetch_prices(db: Session, commodity: str, state: str | None = None, district: str | None = None, limit: int = 100) -> dict:
    s = get_settings()
    if not s.market_configured:
        raise MarketNotConfigured(
            "Official market prices are not configured. Set DATA_GOV_IN_API_KEY to enable AGMARKNET prices."
        )
    params = {"api-key": s.DATA_GOV_IN_API_KEY, "format": "json", "limit": str(limit),
              "filters[commodity]": commodity.strip().title()}
    if state:
        params["filters[state]"] = state.strip().title()
    if district:
        params["filters[district]"] = district.strip().title()
    url = f"{s.DATA_GOV_IN_BASE_URL.rstrip('/')}/{s.DATA_GOV_IN_MARKET_RESOURCE_ID}"
    try:
        with httpx.Client(timeout=s.MARKET_TIMEOUT_SECONDS) as client:
            resp = client.get(url, params=params)
        if resp.status_code != 200:
            raise MarketUnavailable(f"Market price service returned HTTP {resp.status_code}")
        payload = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise MarketUnavailable(f"Market price service unreachable ({exc.__class__.__name__})") from exc
    records = parse_records(payload.get("records") or [])
    now = utcnow()
    for r in records:
        existing = db.query(MarketPrice).filter_by(source=SOURCE_NAME, market=r["market"], commodity=r["commodity"],
                                                   variety=r["variety"], arrival_date=r["arrival_date"]).first()
        if existing:
            existing.min_price, existing.max_price, existing.modal_price = r["min_price"], r["max_price"], r["modal_price"]
            existing.retrieved_at = now
        else:
            db.add(MarketPrice(source=SOURCE_NAME, retrieved_at=now, **r))
    db.commit()
    return {"retrieved_at": now.isoformat(), "count": len(records)}


def cached_prices(db: Session, commodity: str, state: str | None = None, district: str | None = None, limit: int = 200) -> list[MarketPrice]:
    q = db.query(MarketPrice).filter(MarketPrice.commodity.ilike(f"%{commodity}%"))
    if state:
        q = q.filter(MarketPrice.state.ilike(state))
    if district:
        q = q.filter(MarketPrice.district.ilike(f"%{district}%"))
    return q.order_by(MarketPrice.arrival_date.desc()).limit(limit).all()


def price_view(db: Session, commodity: str, state: str | None, district: str | None, refresh: bool = True) -> dict:
    """Try a live retrieval; on failure show cached records clearly marked as historical."""
    status, reason, retrieved = "current", None, None
    if refresh:
        try:
            retrieved = fetch_prices(db, commodity, state, district)["retrieved_at"]
        except MarketNotConfigured as exc:
            return {"status": "not_configured", "reason": str(exc), "records": [], "source": SOURCE_NAME}
        except MarketUnavailable as exc:
            status, reason = "unavailable", str(exc)
    rows = cached_prices(db, commodity, state, district)
    today = date.today()
    records = [
        {"commodity": r.commodity, "variety": r.variety, "grade": r.grade, "state": r.state, "district": r.district,
         "market": r.market, "arrival_date": r.arrival_date.isoformat(), "min_price": r.min_price,
         "max_price": r.max_price, "modal_price": r.modal_price, "price_unit": r.price_unit,
         "retrieved_at": aware(r.retrieved_at).isoformat(), "age_days": (today - r.arrival_date).days}
        for r in rows
    ]
    if status == "unavailable" and records:
        status = "historical"
    return {"status": status, "reason": reason, "retrieved_at": retrieved, "records": records, "source": SOURCE_NAME,
            "note": "Prices are wholesale mandi prices in INR per quintal as published by AGMARKNET."}
