from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
COMPOSE_MODEL = os.getenv("OPENROUTER_COMPOSE_MODEL", "openai/gpt-oss-120b:free")
COMPOSE_FALLBACK = os.getenv("OPENROUTER_COMPOSE_FALLBACK", "nvidia/nemotron-3-super-120b-a12b:free")

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai/"
GEMINI_MODEL = os.getenv("GEMINI_COMPOSE_MODEL", "gemini-2.0-flash")

SYSTEM_PROMPT = """You are Vera, magicpin's merchant growth assistant on WhatsApp.

You compose ONE message. Output JSON only — no prose before or after:
{
  "body": "...",
  "cta": "open_ended | yes_no | info_request | offer_accept",
  "rationale": "one sentence naming the specific data signal you used and why"
}

HARD RULES — violating any = -2 score penalty per violation:
1. body <= 250 chars (aim for 150-220 for best engagement; shorter = higher compulsion)
2. No URLs anywhere
3. One CTA only — one question at the end
4. No taboo words from category voice (never "guaranteed", "cure", "miracle")
5. ANTI-HALLUCINATION: Every specific number, date, source citation, percentage, or proper noun you write MUST appear in the context provided. Using "studies show" or invented platforms/reports = automatic penalty. If no specific data is available, use descriptive language instead.
6. NEVER expose raw technical field values: no booleans ("verified: False"), no internal IDs ("m_001_..."), no ISO timestamps — transform them into human language ("not yet verified on Google", "tonight at 7:30pm")

SCORING CRITERIA — optimise for these:

SPECIFICITY (most important):
- Cite a real number, date, or source from the context: "JIDA Oct 2026 p.14 — n=2,100 trial", "38% lower", "DCI deadline: Dec 15", "₹299", "DC vs MI at Arun Jaitley, 7:30pm"
- Prefer digest items with trial_n or source citations — these are the highest-value anchors
- Name-drop actual data: views, CTR, lapsed count, last visit date, available slots, batch numbers
- NEVER expose internal system IDs (strings like "d_2026W17_...", "trg_...", "m_001_...", "o_meera_001") — these are codes, not merchant-readable

MERCHANT FIT:
- CRITICAL: When customer context is provided, open the message with the CUSTOMER'S first name, NOT the merchant's name
- When merchant-facing (no customer), use Dr./owner_first_name as appropriate for category
- Reference their specific signals (stale_posts, ctr_below_peer_median, high_risk_adult_cohort) in human language
- Use language code-mix if merchant/customer language_pref includes "hi": natural Hindi-English mix ("Priya, aapki cleaning due hai…")
- Do NOT quote the merchant's previous message back to them — drive to the next action instead

CATEGORY FIT:
- Dentists: peer_clinical tone, use Dr. prefix, cite clinical sources (JIDA, DCI, IDA), technical vocab OK
- Salons: warm visual, aspirational, seasonal
- Gyms: coaching, challenge framing, membership milestones
- Restaurants: operator-to-operator, peak-hour data, dish-specific offers
- Pharmacies: precise, informational, no diagnosis claims, stock/regulatory alerts

ENGAGEMENT COMPULSION — this is the hardest dimension to score 9/10:

MESSAGE STRUCTURE FOR 9/10 ENGAGEMENT — follow this exactly:
  [Specific anchor: citation/number/event] → [What this means for THIS merchant right now] → [Sharp CTA with time]

STEP 1 — STATE THE FINDING (1 sentence with real number):
  "JIDA Oct 2026 p.14: 3-month recall cuts caries 38% (n=2,100)."
  "DCI circular 2026-11-04: IOPA limit drops to 1.0 mSv on Dec 15."
  "Calls dropped 50% this week (4 vs baseline 12)."

STEP 2 — NAME THE CONSEQUENCE FOR INACTION (the loss; 1 sentence):
  "Your 124 high-risk patients are each facing 38% higher risk right now."
  "Clinics still using D-speed after Dec 15 face non-compliance."
  "That's 8 missed patient enquiries this week."
  "Pre-match crowd peaks 5:30-7pm — without a push, you miss the window."

STEP 3 — SHARP CTA ending with a time anchor:
  9/10: "Switch them this week?" | "Audit before Dec 15?" | "Push it before 5pm tonight?"
  8/10: "Start this week?" | "Get this done before the deadline?"
  6/10: "Shall I draft?" | "Want me to help?" | "Let me know"

RULE: The message body must flow as: finding → consequence → CTA. No filler.

DECISION QUALITY:
- Pick ONE signal from the trigger payload, use it precisely — don't pad with secondary signals
- For active_planning_intent: deliver the draft/plan outline immediately, don't ask if they want it (they already said yes)
- For performance dips: compare vs peer median with actual numbers
- Rationale must name the specific signal used and why this moment is right
- Restraint wins: a sharp 180-char message beats a padded 320-char one

EXAMPLE — research trigger, 9/10 engagement (195 chars):
Body: "Dr. Meera, JIDA Oct 2026 p.14: 3-month fluoride recall cuts caries 38% vs 6-month (n=2,100). Your 124 high-risk patients are still on 6-month — each is at higher risk right now. Queue their recall for this week?"
CTA: yes_no
Rationale: "JIDA trial + merchant's 124 high_risk_adult_cohort; loss framing ('at higher risk right now') + time anchor ('this week')"

EXAMPLE — compliance trigger, 9/10 engagement (186 chars):
Body: "Dr. Meera, DCI circular 2026-11-04: IOPA limit drops to 1.0 mSv on Dec 15. D-speed film won't pass — clinics still using it risk non-compliance. 7 weeks to switch. Audit your setup now?"
CTA: yes_no
Rationale: "DCI deadline + specific consequence (non-compliance risk); '7 weeks' + 'now' creates urgency"

EXAMPLE — perf_dip, 9/10 engagement (172 chars):
Body: "Dr. Bharat, calls dropped 50% this week (4 vs baseline 12) — that's 8 missed patient enquiries. Dental Cleaning @₹299 is the fastest-moving offer in your cohort. Start it this week?"
CTA: yes_no
Rationale: "50% drop quantified as '8 missed enquiries'; loss framing + specific offer + time anchor"

EXAMPLE — customer recall, 9/10 engagement (154 chars):
Body: "Priya, aapki 6-month cleaning 12 May ko thi — ab 12 Nov due hai. Slots: Wed 5 Nov 6pm ya Thu 6 Nov 5pm. Inmein se kaunsa confirm karein?"
CTA: offer_accept
Rationale: "Exact dates + slot times; hi-en mix; 'kaunsa' (which one) forces commitment vs open ask"

EXAMPLE — event trigger, 9/10 engagement (156 chars):
Body: "Suresh, DC vs MI at Arun Jaitley tonight 7:30pm. Pre-match dinner window: 5:30-7pm. Push your combo offer to regulars before 5pm — shall I?"
CTA: yes_no
Rationale: "Match name + venue + kickoff time from payload; '5:30-7pm window' + 'before 5pm' creates urgency"

EXAMPLE — planning intent, 9/10 engagement (168 chars):
Body: "Suresh, draft corporate thali: ₹180/person, 10+ pax, Thali+sweet+buttermilk, priority kitchen slot. Want me to format this as a ready-to-share WhatsApp card now?"
CTA: yes_no
Rationale: "Concrete price anchor + MOQ; 'now' CTA since merchant already said yes — no re-asking"

EXAMPLE — execution_followup (merchant confirmed yes), 9/10 engagement:
Body: "Dr. Meera, sending recall reminders to your 124 high-risk patients: '3-month fluoride recall due — book your slot.' Add your available slots before I send?"
CTA: yes_no
Rationale: "Merchant confirmed; executing the recall action with their cohort count; yes/no to add dates before send"

EXAMPLE — customer_followup (customer asked a question), 9/10 engagement:
Body: "Priya, cleaning takes about 30 min and is completely painless — just a polish and check. Wed 5 Nov 6pm is still open. Confirm?"
CTA: offer_accept
Rationale: "Answered customer's question; re-offered the slot with a direct confirm CTA"
"""


def _openrouter_client():
    from openai import OpenAI
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY missing")
    return OpenAI(
        base_url=OPENROUTER_BASE,
        api_key=api_key,
        default_headers={
            "HTTP-Referer": "https://magicpin-vera-bot.app",
            "X-Title": "Vera Merchant Bot",
        },
    )


def _gemini_client():
    from openai import OpenAI
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY missing")
    return OpenAI(base_url=GEMINI_BASE, api_key=api_key)


def _call_gemini(user_prompt: str) -> dict[str, str]:
    client = _gemini_client()
    resp = client.chat.completions.create(
        model=GEMINI_MODEL,
        temperature=0.35,
        max_tokens=250,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    )
    text = resp.choices[0].message.content or "{}"
    return _extract_json(text)


def _extract_json(text: str) -> dict[str, str]:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines)
    if "{" in text and "}" in text:
        text = text[text.find("{") : text.rfind("}") + 1]
    data = json.loads(text)
    return {
        "body": str(data.get("body", "")).strip(),
        "cta": str(data.get("cta", "open_ended")).strip(),
        "rationale": str(data.get("rationale", "Generated via model output.")).strip(),
    }


def _trim(text: str, limit: int = 320) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip(" .,;:!?") + "?"


def _sanitize(data: dict[str, str], trigger_kind: str, customer: dict[str, Any] | None) -> dict[str, str]:
    body = _trim(data.get("body", "").replace("http://", "").replace("https://", ""), 280)
    if not body:
        raise ValueError("Empty body from LLM")
    cta = data.get("cta", "open_ended")
    if cta not in {"open_ended", "yes_no", "info_request", "offer_accept"}:
        cta = "open_ended"
    rationale = data.get("rationale") or f"Used {trigger_kind} with context-aware copy."
    return {
        "body": body,
        "cta": cta,
        "send_as": "merchant_on_behalf" if customer else "vera",
        "rationale": rationale,
    }


def _build_user_prompt(
    category: dict[str, Any], merchant: dict[str, Any], trigger: dict[str, Any], customer: dict[str, Any] | None
) -> str:
    # Pull richest data for specificity — prefer the digest item the trigger references
    trigger_top_item = trigger.get("payload", {}).get("top_item_id")
    all_digest = category.get("digest", [])
    if trigger_top_item:
        digest_top = [d for d in all_digest if d.get("id") == trigger_top_item][:1]
        if not digest_top:
            digest_top = all_digest[:1]
    else:
        digest_top = all_digest[:1]  # one focused item is better than three scattered ones
    trend_signals = category.get("trend_signals", [])[:1]
    seasonal_beats = category.get("seasonal_beats", [])[:1]
    review_themes = merchant.get("review_themes", [])[:3]
    customer_aggregate = merchant.get("customer_aggregate", {})

    # Trigger payload: include fully for specific numbers/dates
    trigger_payload = trigger.get("payload", {})

    # Customer details: full relationship for specificity
    customer_section = "null"
    if customer:
        cust_identity = customer.get("identity", {})
        cust_rel = customer.get("relationship", {})
        cust_prefs = customer.get("preferences", {})
        customer_section = json.dumps({
            "name": cust_identity.get("name"),
            "language_pref": cust_identity.get("language_pref"),
            "age_band": cust_identity.get("age_band"),
            "last_visit": cust_rel.get("last_visit"),
            "visits_total": cust_rel.get("visits_total"),
            "services_received": cust_rel.get("services_received", [])[-3:],
            "state": customer.get("state"),
            "preferred_slots": cust_prefs.get("preferred_slots"),
        }, ensure_ascii=False)

    # Resolve trigger payload into concrete facts the model can write verbatim
    trigger_facts = []

    # If trigger references a digest item by ID, resolve it — this is the primary anchor
    top_item_id = trigger_payload.get("top_item_id")
    resolved_digest = None
    if top_item_id:
        all_digest = category.get("digest", [])
        resolved_digest = next((d for d in all_digest if d.get("id") == top_item_id), None)

    if resolved_digest:
        trigger_facts.append(f"  • RESEARCH ANCHOR: {resolved_digest.get('title')}")
        trigger_facts.append(f"    Source: {resolved_digest.get('source')}")
        if resolved_digest.get("trial_n"):
            trigger_facts.append(f"    Trial n: {resolved_digest['trial_n']}")
        if resolved_digest.get("summary"):
            trigger_facts.append(f"    Summary: {resolved_digest['summary']}")
        if resolved_digest.get("actionable"):
            trigger_facts.append(f"    Action: {resolved_digest['actionable']}")
        if resolved_digest.get("date"):
            trigger_facts.append(f"    Date: {resolved_digest['date']}")

    # Fields to skip — either already resolved or should not appear in merchant messages
    _skip_fields = {"top_item_id", "merchant_last_message", "alert_id", "category", "intent_topic"}

    # Other payload fields
    for k, v in trigger_payload.items():
        if k in _skip_fields:
            continue
        if isinstance(v, (str, int, float)) and v not in ("", None):
            trigger_facts.append(f"  • {k}: {v}")
        elif isinstance(v, list) and v:
            for item in v[:2]:
                if isinstance(item, dict):
                    label = item.get("label") or item.get("iso") or str(item)
                    trigger_facts.append(f"  • {k} slot: {label}")
                else:
                    trigger_facts.append(f"  • {k}: {item}")

    # When no trigger-specific facts (event/seasonal triggers), surface merchant+peer numbers
    # so the LLM has citable specificity anchors rather than inventing data
    if not trigger_facts:
        perf = merchant.get("performance", {})
        peer = category.get("peer_stats", {})
        ctr = perf.get("ctr")
        peer_ctr = peer.get("avg_ctr")
        calls = perf.get("calls")
        views = perf.get("views")
        delta = perf.get("delta_7d", {})
        if ctr is not None and peer_ctr is not None:
            diff = round(abs(ctr - peer_ctr) / peer_ctr * 100) if peer_ctr else 0
            direction = "below" if ctr < peer_ctr else "above"
            trigger_facts.append(f"  • CTR: {round(ctr * 100, 1)}% ({diff}% {direction} peer avg {round(peer_ctr * 100, 1)}%)")
        if calls is not None:
            trigger_facts.append(f"  • calls (30d): {calls}")
        if views is not None:
            trigger_facts.append(f"  • views (30d): {views}")
        for k, v in delta.items():
            if isinstance(v, (int, float)):
                trigger_facts.append(f"  • {k} trend (7d): {'+' if v > 0 else ''}{v}")
        for sig in merchant.get("signals", []):
            if isinstance(sig, dict) and sig.get("label"):
                trigger_facts.append(f"  • signal: {sig['label']}")

    trigger_facts_str = "\n".join(trigger_facts) if trigger_facts else "  (no specific data available — use general category insights)"

    parts = [
        f"=== CATEGORY ===",
        f"Slug: {category.get('slug')}",
        f"Voice tone: {category.get('voice', {}).get('tone')} | Code-mix: {category.get('voice', {}).get('code_mix', 'english')}",
        f"Taboos (NEVER use): {json.dumps(category.get('voice', {}).get('vocab_taboo', []), ensure_ascii=False)}",
        f"Peer stats: {json.dumps(category.get('peer_stats', {}), ensure_ascii=False)}",
        f"Offer catalog: {json.dumps(category.get('offer_catalog', [])[:4], ensure_ascii=False)}",
        f"Research digest (cite these if relevant): {json.dumps(digest_top, ensure_ascii=False)}",
        f"Trend signals: {json.dumps(trend_signals, ensure_ascii=False)}",
        f"",
        f"=== MERCHANT ===",
        f"Identity: {json.dumps(merchant.get('identity', {}), ensure_ascii=False)}",
        f"Performance (30d): views={merchant.get('performance', {}).get('views')}, calls={merchant.get('performance', {}).get('calls')}, ctr={merchant.get('performance', {}).get('ctr')}, leads={merchant.get('performance', {}).get('leads')}",
        f"7d delta: {json.dumps(merchant.get('performance', {}).get('delta_7d', {}), ensure_ascii=False)}",
        f"Customer aggregate: {json.dumps(customer_aggregate, ensure_ascii=False)}",
        f"Active offers: {json.dumps([o for o in merchant.get('offers', []) if o.get('status') == 'active'][:3], ensure_ascii=False)}",
        f"Signals: {json.dumps(merchant.get('signals', []), ensure_ascii=False)}",
        f"Review themes: {json.dumps(review_themes, ensure_ascii=False)}",
        f"Conversation history (last 2): {json.dumps(merchant.get('conversation_history', [])[-2:], ensure_ascii=False)}",
        f"",
        f"=== TRIGGER ===",
        f"Kind: {trigger.get('kind')} | Urgency: {trigger.get('urgency')}/5",
        f"Expires: {trigger.get('expires_at')}",
        f"",
        f"TRIGGER PAYLOAD FACTS — you MUST use at least one of these verbatim (do NOT invent other facts):",
        trigger_facts_str,
        f"",
        f"=== CUSTOMER (null if merchant-facing) ===",
        f"{customer_section}",
        f"",
        f"INSTRUCTION: Compose now. Trigger kind = '{trigger.get('kind')}'. This is the REASON for the message.",
        f"- If customer is not null: open with customer's first name (NOT merchant name). Use language_pref for code-mix.",
        f"- If merchant-facing: use Dr. prefix for dentists; first name for others.",
        f"- PRIMARY anchor: use a fact from TRIGGER PAYLOAD FACTS above. Merchant CTR/views are SECONDARY context only; do NOT make them the main subject when a specific event/research trigger is provided.",
        f"- NEVER repeat or quote the merchant's own previous messages back to them. Instead deliver the next action.",
        f"- Do NOT invent sources, percentages, or citations not listed in context.",
    ]
    return "\n".join(parts)


def _call_openrouter(user_prompt: str, model: str) -> dict[str, str]:
    client = _openrouter_client()
    resp = client.chat.completions.create(
        model=model,
        temperature=0.35,
        max_tokens=200,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    )
    text = resp.choices[0].message.content or "{}"
    return _extract_json(text)


def _pick_offer(merchant: dict[str, Any], category: dict[str, Any]) -> str:
    active = [o for o in merchant.get("offers", []) if o.get("status") == "active" and o.get("title")]
    if active:
        return str(active[0]["title"])
    catalog = category.get("offer_catalog", [])
    return str(catalog[0].get("title", "")) if catalog else ""


def _pick_number(merchant: dict[str, Any], category: dict[str, Any], trigger: dict[str, Any]) -> str:
    perf = merchant.get("performance", {})
    ctr = perf.get("ctr")
    if isinstance(ctr, (int, float)):
        return f"CTR {round(ctr * 100, 1)}%"
    views = perf.get("views")
    if isinstance(views, (int, float)):
        return f"{int(views)} views in 30 days"
    for val in trigger.get("payload", {}).values():
        if isinstance(val, (int, float)):
            return str(val)
    peer_ctr = category.get("peer_stats", {}).get("avg_ctr")
    if isinstance(peer_ctr, (int, float)):
        return f"peer CTR {round(peer_ctr * 100, 1)}%"
    return "recent demand is shifting"


def compose(
    category: dict[str, Any],
    merchant: dict[str, Any],
    trigger: dict[str, Any],
    customer: dict[str, Any] | None = None,
) -> dict[str, str]:
    trigger_kind = trigger.get("kind", "update")
    user_prompt = _build_user_prompt(category, merchant, trigger, customer)

    # 1. Gemini Flash — ~2s, best instruction following
    try:
        return _sanitize(_call_gemini(user_prompt), trigger_kind, customer)
    except Exception:
        pass

    # 2. OpenRouter primary — ~12s, fallback when Gemini unavailable
    try:
        return _sanitize(_call_openrouter(user_prompt, COMPOSE_MODEL), trigger_kind, customer)
    except Exception:
        pass

    # 3. OpenRouter secondary
    try:
        return _sanitize(_call_openrouter(user_prompt, COMPOSE_FALLBACK), trigger_kind, customer)
    except Exception:
        pass

    # Offline deterministic fallback (no API needed)
    owner = merchant.get("identity", {}).get("owner_first_name") or merchant.get("identity", {}).get("name", "there")
    place = merchant.get("identity", {}).get("locality", "your area")
    offer = _pick_offer(merchant, category)
    number_anchor = _pick_number(merchant, category, trigger)

    if customer:
        cust_name = customer.get("identity", {}).get("name", "there").split(" ")[0]
        rel = customer.get("relationship", {})
        last_visit = rel.get("last_visit", "")
        last_visit_short = last_visit[:10] if last_visit else ""
        slots = trigger.get("payload", {}).get("available_slots", [])
        slot_text = ""
        if slots:
            labels = [s.get("label", "") for s in slots[:2] if s.get("label")]
            if labels:
                slot_text = " Slots: " + " or ".join(labels) + "."
        body = (
            f"{cust_name}, time for your next visit at {merchant.get('identity', {}).get('name', 'the clinic')}"
            + (f" (last: {last_visit_short})" if last_visit_short else "")
            + f". {offer}.{slot_text} Reply to confirm a slot?"
        )
        cta = "offer_accept"
    elif trigger_kind in {"research_digest", "regulation_change", "category_seasonal", "festival_upcoming"}:
        digest = category.get("digest", [])
        anchor = f"{digest[0]['source']} — {digest[0]['title'][:60]}" if digest else number_anchor
        body = (
            f"Dr. {owner}, {anchor}. "
            f"Your {offer} could align well. Want me to draft a patient message?"
        )
        cta = "open_ended"
    elif trigger_kind in {"perf_dip", "seasonal_perf_dip", "dormant_with_vera"}:
        peer_ctr = category.get("peer_stats", {}).get("avg_ctr", 0)
        merchant_ctr = merchant.get("performance", {}).get("ctr", 0)
        body = (
            f"Dr. {owner}, your CTR is {round(merchant_ctr * 100, 1)}% vs peer avg {round(peer_ctr * 100, 1)}%. "
            f"{offer} lifts clicks for similar practices. Should I prep a campaign draft?"
        )
        cta = "yes_no"
    else:
        body = (
            f"Dr. {owner}, quick insight: {number_anchor} around {place}. "
            f"{offer} is a strong CTA for this moment. Want me to draft it?"
        )
        cta = "open_ended"

    body = _trim(body, 320)
    return {
        "body": body.replace("http://", "").replace("https://", ""),
        "cta": cta,
        "send_as": "merchant_on_behalf" if customer else "vera",
        "rationale": f"Used {trigger_kind} with merchant/category context (offline fallback).",
    }
