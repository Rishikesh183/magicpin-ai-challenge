from __future__ import annotations

import re
from datetime import datetime, timezone
from time import monotonic
from typing import Any, Literal
from uuid import uuid4

from dateutil.parser import isoparse
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from autoreply import is_auto_reply
from compose import compose
from intent import classify_intent
from store import InMemoryStore


app = FastAPI(title="magicpin Vera Challenge Bot", version="1.0.0")
store = InMemoryStore()
STARTED_AT = monotonic()


class ContextRequest(BaseModel):
    scope: Literal["category", "merchant", "customer", "trigger"]
    context_id: str
    version: int = Field(ge=1)
    payload: dict[str, Any]
    delivered_at: str | None = None


class TickRequest(BaseModel):
    now: str
    available_triggers: list[str]


class ReplyRequest(BaseModel):
    conversation_id: str
    merchant_id: str | None = None
    customer_id: str | None = None
    from_role: str   # "merchant" or "customer"
    message: str
    received_at: str
    turn_number: int


@app.get("/v1/healthz")
def healthz() -> dict[str, Any]:
    return {
        "status": "ok",
        "uptime_seconds": int(monotonic() - STARTED_AT),
        "contexts_loaded": store.counts(),
    }


@app.get("/v1/metadata")
def metadata() -> dict[str, Any]:
    return {
        "team_name": "Rishikesh",
        "model": "openrouter:openai/gpt-oss-120b:free (fallback: nvidia/nemotron-3-super-120b-a12b:free)",
        "approach": "4-context composer with from_role branching, intent classifier, and auto-reply filter",
        "contact_email": "rishikesh@gmail.com",
        "version": "2.0.0",
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/v1/context")
def context(req: ContextRequest) -> dict[str, Any]:
    accepted, current_version = store.upsert_context(req.scope, req.context_id, req.version, req.payload)
    if not accepted:
        return JSONResponse(
            status_code=409,
            content={"accepted": False, "reason": "stale_version", "current_version": current_version},
        )
    return {
        "accepted": True,
        "ack_id": f"ack_{req.context_id}_v{req.version}",
        "stored_at": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/v1/tick")
def tick(req: TickRequest) -> dict[str, Any]:
    _ = isoparse(req.now)
    actions: list[dict[str, Any]] = []

    candidate_triggers: list[dict[str, Any]] = []
    for trigger_id in req.available_triggers:
        trigger = store.get_trigger(trigger_id)
        if not trigger:
            continue
        if store.was_suppressed(trigger.get("suppression_key")):
            continue
        candidate_triggers.append(trigger)

    candidate_triggers.sort(key=lambda x: int(x.get("urgency", 0)), reverse=True)
    for trigger in candidate_triggers[:2]:  # top 2 by urgency: Gemini ~2s/call = ~4s total, safe under 15s budget
        merchant_id = trigger.get("merchant_id")
        customer_id = trigger.get("customer_id")
        if not merchant_id:
            continue
        merchant = store.get_payload("merchant", merchant_id)
        if not merchant:
            continue
        category_slug = merchant.get("category_slug")
        category = store.get_payload("category", category_slug) if category_slug else None
        if not category:
            continue
        customer = store.get_payload("customer", customer_id) if customer_id else None

        generated = compose(category=category, merchant=merchant, trigger=trigger, customer=customer)
        conversation_id = f"conv_{merchant_id}_{trigger.get('id', uuid4().hex)}"
        conv = store.get_or_create_conversation(conversation_id, merchant_id, customer_id)
        conv.suppression_key = trigger.get("suppression_key")

        now_dt = datetime.now(timezone.utc)
        store.remember_sent_message(conversation_id, generated["body"], now_dt, trigger.get("suppression_key"))
        store.mark_suppressed(trigger.get("suppression_key"))

        actions.append(
            {
                "conversation_id": conversation_id,
                "merchant_id": merchant_id,
                "customer_id": customer_id,
                "send_as": generated["send_as"],
                "trigger_id": trigger.get("id"),
                "template_name": f"vera_{trigger.get('kind', 'generic')}_v1",
                "template_params": [merchant.get("identity", {}).get("owner_first_name", "Merchant"), generated["body"]],
                "body": generated["body"],
                "cta": generated["cta"],
                "suppression_key": trigger.get("suppression_key", f"{trigger.get('kind', 'generic')}:{merchant_id}"),
                "rationale": generated["rationale"],
            }
        )
    return {"actions": actions}


def _handle_customer_reply(req: ReplyRequest) -> dict[str, Any]:
    """Customer replied — respond in customer voice, addressed to the customer."""
    customer = store.get_payload("customer", req.customer_id) if req.customer_id else None
    merchant = store.get_payload("merchant", req.merchant_id) if req.merchant_id else None

    cust_identity = (customer or {}).get("identity", {})
    cust_name = (cust_identity.get("name") or "there").split()[0]
    lang_pref = cust_identity.get("language_pref", "")
    hi_en = "hi" in lang_pref.lower() or "mix" in lang_pref.lower()

    merchant_name = (merchant or {}).get("identity", {}).get("name", "the clinic")

    msg_lower = req.message.lower()
    slot_confirm = any(kw in msg_lower for kw in [
        "yes", "ok", "sure", "confirm", "book", "please", "great", "works", "perfect",
        "sounds good", "that works", "wednesday", "thursday", "friday", "6pm", "5pm", "7pm",
    ])

    if slot_confirm:
        # Extract slot datetime from message: "Wed 5 Nov, 6pm" / "Nov 5 at 6pm"
        slot_match = re.search(
            r'((?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\s+\d+\s+\w+|\d+\s+\w+)[\s,]*(\d+(?::\d+)?\s*[ap]m)',
            req.message, re.IGNORECASE,
        )
        slot_text = slot_match.group(0).strip().rstrip(",") if slot_match else ""

        if hi_en:
            body = (
                f"{cust_name}, booking confirm ho gayi — {slot_text}. {merchant_name} mein milte hain!"
                if slot_text else
                f"{cust_name}, appointment confirm ho gayi! {merchant_name} mein milte hain. Koi sawaal ho toh batayein."
            )
        else:
            body = (
                f"Confirmed, {cust_name}! See you at {merchant_name} on {slot_text}. Any questions before then?"
                if slot_text else
                f"Confirmed, {cust_name}! Your appointment is booked at {merchant_name}. See you then!"
            )

        body = body[:250]
        sent_at = datetime.now(timezone.utc)
        store.remember_sent_message(req.conversation_id, body, sent_at)
        return {
            "action": "send",
            "body": body,
            "cta": "open_ended",
            "rationale": f"Customer slot confirmation; booking confirmed to {cust_name} in {'Hindi-English' if hi_en else 'English'}.",
        }

    # Non-confirmation customer reply — compose a contextual follow-up in customer voice
    if not req.merchant_id or not merchant:
        return {"action": "wait", "wait_seconds": 3600, "rationale": "Missing merchant context for customer reply."}
    category = store.get_payload("category", merchant.get("category_slug"))
    if not category:
        return {"action": "wait", "wait_seconds": 3600, "rationale": "Category context unavailable."}

    conv = store.get_conversation(req.conversation_id)
    last_bot = (conv.last_bot_message or "") if conv else ""
    pseudo_trigger = {
        "id": f"customer_reply_{req.conversation_id}",
        "kind": "customer_followup",
        "merchant_id": req.merchant_id,
        "customer_id": req.customer_id,
        "payload": {
            "customer_response": req.message,
            **({"last_bot_message": last_bot[:120]} if last_bot else {}),
        },
        "urgency": 3,
    }
    generated = compose(category=category, merchant=merchant, trigger=pseudo_trigger, customer=customer)
    sent_at = datetime.now(timezone.utc)
    store.remember_sent_message(req.conversation_id, generated["body"], sent_at)
    return {"action": "send", "body": generated["body"], "cta": generated["cta"], "rationale": generated["rationale"]}


def _handle_merchant_reply(req: ReplyRequest) -> dict[str, Any]:
    """Merchant replied — classify intent and respond contextually."""
    intent = classify_intent(req.message).get("intent", "NEUTRAL")

    if intent == "COMPLAINT":
        store.mark_conversation_ended(req.conversation_id)
        return {"action": "end", "rationale": "Merchant requested stop or expressed complaint."}

    if intent == "JOIN_INTENT":
        body = "Perfect, starting your onboarding now. Next step: I'll confirm your business details and proceed with setup. Ready to go?"
        return {"action": "send", "body": body, "cta": "yes_no", "rationale": "Join intent detected; moved directly to onboarding — no qualification, straight to next step."}

    if intent == "OFFER_HELP":
        msg_lower = req.message.lower()
        offer_creation = any(sig in msg_lower for sig in [
            "add offer", "create offer", "post offer", "new offer", "create campaign", "run promotion", "create a promotion",
        ])
        if offer_creation:
            body = "I can help create an offer now. Share service + price (example: Haircut @ 99) and I will draft the full message."
            return {"action": "send", "body": body, "cta": "info_request", "rationale": "Offer creation intent detected; asked for minimum details to execute."}
        # General help request — fall through to context-aware compose

    if not req.merchant_id:
        return {"action": "wait", "wait_seconds": 3600, "rationale": "Missing merchant context in reply payload."}
    merchant = store.get_payload("merchant", req.merchant_id)
    if not merchant:
        return {"action": "wait", "wait_seconds": 3600, "rationale": "Merchant context unavailable."}
    category = store.get_payload("category", merchant.get("category_slug"))
    if not category:
        return {"action": "wait", "wait_seconds": 3600, "rationale": "Category context unavailable."}

    customer = store.get_payload("customer", req.customer_id) if req.customer_id else None

    conv = store.get_conversation(req.conversation_id)
    last_bot = (conv.last_bot_message or "") if conv else ""

    if intent == "POSITIVE_SIGNAL":
        # Merchant said yes — deliver the execution step immediately, don't re-ask
        pseudo_trigger = {
            "id": f"exec_{req.conversation_id}",
            "kind": "execution_followup",
            "merchant_id": req.merchant_id,
            "payload": {
                "merchant_confirmed": True,
                "confirmed_reply": req.message,
                **({"last_bot_message": last_bot[:120]} if last_bot else {}),
            },
            "urgency": 4,
        }
    else:
        # NEUTRAL or general OFFER_HELP — context-aware follow-up
        pseudo_trigger = {
            "id": f"reply_{req.conversation_id}",
            "kind": "reply_followup",
            "merchant_id": req.merchant_id,
            "customer_id": req.customer_id,
            "payload": {
                "merchant_reply": req.message,
                **({"last_bot_message": last_bot[:120]} if last_bot else {}),
            },
            "urgency": 3,
        }

    generated = compose(category=category, merchant=merchant, trigger=pseudo_trigger, customer=customer)
    sent_at = datetime.now(timezone.utc)
    store.remember_sent_message(req.conversation_id, generated["body"], sent_at)
    return {"action": "send", "body": generated["body"], "cta": generated["cta"], "rationale": generated["rationale"]}


@app.post("/v1/reply")
def reply(req: ReplyRequest) -> dict[str, Any]:
    conv = store.get_or_create_conversation(req.conversation_id, req.merchant_id, req.customer_id)
    if conv.ended:
        return {"action": "end", "rationale": "Conversation is already closed."}

    received_at = isoparse(req.received_at)
    auto = is_auto_reply(req.message, received_at=received_at, sent_at=conv.last_sent_at)
    if auto:
        conv.auto_reply_streak += 1
        if conv.auto_reply_streak >= 3:
            store.mark_conversation_ended(req.conversation_id)
            return {"action": "end", "rationale": "Auto-reply repeated 3 times; ending conversation."}
        if conv.auto_reply_streak >= 2:
            return {"action": "wait", "wait_seconds": 86400, "rationale": "Repeated auto-reply; waiting 24 hours."}
        return {"action": "wait", "wait_seconds": 14400, "rationale": "Detected auto-reply; waiting for owner response."}

    conv.auto_reply_streak = 0

    if req.from_role == "customer":
        return _handle_customer_reply(req)
    return _handle_merchant_reply(req)