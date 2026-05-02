from __future__ import annotations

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
    from_role: str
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
        "approach": "4-context composer with OpenRouter, intent classifier, and auto-reply filter",
        "contact_email": "rishikesh@gmail.com",
        "version": "1.0.0",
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
    for trigger in candidate_triggers[:1]:  # top 1 by urgency: ~9s per LLM call, stays under 15s simulator budget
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
    intent = classify_intent(req.message).get("intent", "NEUTRAL")

    if intent == "COMPLAINT":
        store.mark_conversation_ended(req.conversation_id)
        return {"action": "end", "rationale": "Merchant requested stop or expressed complaint."}
    if intent == "JOIN_INTENT":
        body = "Perfect, starting your onboarding now. Next step: I'll confirm your business details and proceed with setup. Ready to go?"
        return {"action": "send", "body": body, "cta": "yes_no", "rationale": "Join intent detected; moved directly to onboarding — no qualification, straight to next step."}
    if intent == "OFFER_HELP":
        body = "I can help create an offer now. Share service + price (example: Haircut @ 99) and I will draft the full message."
        return {"action": "send", "body": body, "cta": "info_request", "rationale": "Offer-help intent detected; asked for minimum details to execute."}
    if intent == "POSITIVE_SIGNAL":
        body = "Perfect. Should I draft the final message now and keep it under 320 characters for quick WhatsApp send?"
        return {"action": "send", "body": body, "cta": "yes_no", "rationale": "Positive signal detected; advancing to execution."}

    if not req.merchant_id:
        return {"action": "wait", "wait_seconds": 3600, "rationale": "Missing merchant context in reply payload."}
    merchant = store.get_payload("merchant", req.merchant_id)
    if not merchant:
        return {"action": "wait", "wait_seconds": 3600, "rationale": "Merchant context unavailable."}
    category = store.get_payload("category", merchant.get("category_slug"))
    if not category:
        return {"action": "wait", "wait_seconds": 3600, "rationale": "Category context unavailable."}

    pseudo_trigger = {
        "id": f"reply_{req.conversation_id}",
        "kind": "reply_followup",
        "merchant_id": req.merchant_id,
        "customer_id": req.customer_id,
        "payload": {"summary": req.message},
        "urgency": 3,
    }
    customer = store.get_payload("customer", req.customer_id) if req.customer_id else None
    generated = compose(category=category, merchant=merchant, trigger=pseudo_trigger, customer=customer)
    sent_at = datetime.now(timezone.utc)
    store.remember_sent_message(req.conversation_id, generated["body"], sent_at)
    return {"action": "send", "body": generated["body"], "cta": generated["cta"], "rationale": generated["rationale"]}
