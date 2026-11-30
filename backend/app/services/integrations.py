from __future__ import annotations

from app.core.config import get_settings
from app.services import llm_service, weather_service
from app.services.email_service import email_status


def integration_status(check_live: bool = False) -> dict:
    s = get_settings()
    groq = llm_service.status()
    if check_live and groq["configured"]:
        try:
            r = llm_service.chat([{"role": "user", "content": "Reply with the single word OK."}], max_tokens=5)
            groq["live_check"] = {"status": "ok", "model": r.model, "latency_ms": r.latency_ms}
        except Exception as exc:  # noqa: BLE001 - reported to admin
            groq["live_check"] = {"status": "error", "error": str(exc)}
    weather = {"provider": "Open-Meteo", "configured": True}
    if check_live:
        weather["live_check"] = weather_service.probe()
    return {
        "groq": groq,
        "weather": weather,
        "market_prices": {"provider": "data.gov.in AGMARKNET", "configured": s.market_configured},
        "email": email_status(),
        "embeddings": {"backend": s.EMBEDDING_BACKEND},
    }
