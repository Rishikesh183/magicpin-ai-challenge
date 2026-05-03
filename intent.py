from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
INTENT_MODEL = os.getenv("OPENROUTER_INTENT_MODEL", "nvidia/nemotron-3-super-120b-a12b:free")
INTENT_FALLBACK = os.getenv("OPENROUTER_INTENT_FALLBACK", "openai/gpt-oss-120b:free")

INTENT_SYSTEM = """Classify this merchant WhatsApp reply into EXACTLY ONE label:
JOIN_INTENT     — merchant wants to join/register on the magicpin platform
OFFER_HELP      — merchant explicitly wants to CREATE or ADD a new marketing offer/promotion/discount
COMPLAINT       — merchant wants to stop receiving messages, is frustrated, says "not interested"
POSITIVE_SIGNAL — merchant agrees with, confirms, or says yes to the bot's suggestion
NEUTRAL         — general question, clinical/operational topic, or anything that doesn't fit above

Return JSON only: {"intent":"LABEL","confidence":0.0}
"""

JOIN_PHRASES = [
    "want to join", "how to join", "sign me up", "enroll",
    "register", "subscription", "let's do it", "lets do it",
]
OFFER_PHRASES = [
    "add offer", "create offer", "how to post", "campaign", "promotion", "offer",
]
COMPLAINT_PHRASES = [
    "not interested", "stop messaging", "stop sending", "useless",
    "bothering me", "don't message", "do not message",
]
POSITIVE_PHRASES = ["yes", "sounds good", "great", "okay", "ok", "please send", "interested"]


def _parse_intent_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if "{" in text and "}" in text:
        text = text[text.find("{") : text.rfind("}") + 1]
    data = json.loads(text)
    intent = str(data.get("intent", "NEUTRAL")).strip().upper()
    confidence = float(data.get("confidence", 0.6))
    if intent not in {"JOIN_INTENT", "OFFER_HELP", "COMPLAINT", "POSITIVE_SIGNAL", "NEUTRAL"}:
        intent = "NEUTRAL"
    return {"intent": intent, "confidence": max(0.0, min(1.0, confidence))}


def _call_openrouter(body: str, model: str) -> dict[str, Any]:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY missing")
    from openai import OpenAI

    client = OpenAI(
        base_url=OPENROUTER_BASE,
        api_key=api_key,
        default_headers={
            "HTTP-Referer": "https://magicpin-vera-bot.app",
            "X-Title": "Vera Merchant Bot",
        },
    )
    resp = client.chat.completions.create(
        model=model,
        temperature=0.0,
        max_tokens=80,
        messages=[
            {"role": "system", "content": INTENT_SYSTEM},
            {"role": "user", "content": body},
        ],
    )
    text = resp.choices[0].message.content or "{}"
    return _parse_intent_json(text)


def classify_intent(body: str) -> dict[str, Any]:
    text = body.lower().strip()
    if any(p in text for p in JOIN_PHRASES):
        return {"intent": "JOIN_INTENT", "confidence": 0.95}
    if any(p in text for p in OFFER_PHRASES):
        return {"intent": "OFFER_HELP", "confidence": 0.9}
    if any(p in text for p in COMPLAINT_PHRASES):
        return {"intent": "COMPLAINT", "confidence": 0.95}
    if any(p in text for p in POSITIVE_PHRASES):
        return {"intent": "POSITIVE_SIGNAL", "confidence": 0.8}

    # LLM fallback — primary then secondary
    try:
        return _call_openrouter(body, INTENT_MODEL)
    except Exception:
        pass
    try:
        return _call_openrouter(body, INTENT_FALLBACK)
    except Exception:
        pass

    return {"intent": "NEUTRAL", "confidence": 0.6}
