"""Central Groq LLM service - the ONLY hosted LLM provider used by AgriMind AI.

* Reads GROQ_API_KEY / GROQ_MODEL (and optional GROQ_VISION_MODEL) from settings.
* Never falls back to another provider. If Groq is not configured or fails, a
  typed exception is raised and callers show an explicit unavailable status.
* Talks to Groq's OpenAI-compatible REST endpoint with httpx.
"""
from __future__ import annotations

import base64
import json
import logging
import time
from dataclasses import dataclass, field

import httpx

from app.core.config import get_settings

log = logging.getLogger("agrimind.llm")

LANGUAGE_NAMES = {"en": "English", "mr": "Marathi", "hi": "Hindi"}


class LLMNotConfigured(RuntimeError):
    """GROQ_API_KEY / GROQ_MODEL missing."""


class LLMUnavailable(RuntimeError):
    """Groq returned an error, timed out or was unreachable."""


@dataclass
class LLMResult:
    text: str
    model: str
    latency_ms: int
    usage: dict = field(default_factory=dict)

    def json(self) -> dict:
        try:
            return json.loads(self.text)
        except json.JSONDecodeError as exc:
            raise LLMUnavailable("The AI service returned malformed JSON") from exc


def status() -> dict:
    s = get_settings()
    return {
        "provider": "groq",
        "configured": s.groq_configured,
        "model": s.GROQ_MODEL or None,
        "vision_model": s.GROQ_VISION_MODEL or None,
        "vision_configured": bool(s.GROQ_API_KEY and s.GROQ_VISION_MODEL),
    }


def _post(payload: dict) -> LLMResult:
    s = get_settings()
    if not s.groq_configured:
        raise LLMNotConfigured("AI service is not configured. Set GROQ_API_KEY and GROQ_MODEL on the server.")
    started = time.perf_counter()
    try:
        with httpx.Client(timeout=s.GROQ_TIMEOUT_SECONDS) as client:
            resp = client.post(
                f"{s.GROQ_BASE_URL.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {s.GROQ_API_KEY}", "Content-Type": "application/json"},
                json=payload,
            )
    except httpx.HTTPError as exc:
        log.warning("Groq request failed: %s", exc.__class__.__name__)
        raise LLMUnavailable("The AI service (Groq) could not be reached. Please retry.") from exc
    if resp.status_code == 401:
        raise LLMUnavailable("The AI service rejected the configured API key.")
    if resp.status_code == 429:
        raise LLMUnavailable("The AI service rate limit was reached. Please retry shortly.")
    if resp.status_code >= 400:
        log.warning("Groq error %s: %s", resp.status_code, resp.text[:300])
        raise LLMUnavailable(f"The AI service returned an error ({resp.status_code}).")
    data = resp.json()
    try:
        text = data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMUnavailable("Unexpected response from the AI service") from exc
    return LLMResult(
        text=text,
        model=data.get("model", payload.get("model", "")),
        latency_ms=int((time.perf_counter() - started) * 1000),
        usage=data.get("usage") or {},
    )


def chat(
    messages: list[dict],
    *,
    temperature: float = 0.2,
    max_tokens: int = 1200,
    json_mode: bool = False,
) -> LLMResult:
    s = get_settings()
    payload: dict = {
        "model": s.GROQ_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    return _post(payload)


def vision(prompt: str, image_bytes: bytes, mime: str = "image/jpeg", *, max_tokens: int = 900) -> LLMResult:
    s = get_settings()
    if not (s.GROQ_API_KEY and s.GROQ_VISION_MODEL):
        raise LLMNotConfigured("Image screening needs a Groq vision model. Set GROQ_VISION_MODEL on the server.")
    b64 = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "model": s.GROQ_VISION_MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ],
            }
        ],
        "temperature": 0.1,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    return _post(payload)


def language_instruction(lang: str) -> str:
    name = LANGUAGE_NAMES.get(lang, "English")
    if lang == "en":
        return "Respond in clear, simple English suitable for farmers."
    return (
        f"Respond in {name} using simple words a farmer would use. Keep numbers, units, product names and "
        "source titles exactly as given."
    )
