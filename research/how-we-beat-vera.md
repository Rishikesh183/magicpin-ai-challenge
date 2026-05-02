# How We Beat Production Vera

## The 4 gaps we found in Vera

magicpin's production Vera has four documented failure modes. We fixed all four.

### Gap 1 — Auto-reply pollution

**Vera's problem:** Detects WhatsApp auto-replies but wastes 2-3 conversation turns doing it, then re-engages pointlessly.

**Our fix:** `autoreply.py` runs on every `/v1/reply` *before* any LLM call:
1. **Timing heuristic** — reply under 30 seconds with under 6 words and no question mark = auto-reply
2. **Regex patterns** — "I'm currently unavailable", "Thank you for contacting", "Will reply soon", "Our team will respond shortly", "dhanyavaad"
3. **Streak tracking** — 1 auto-reply → wait 4h; 2 → wait 24h; 3 → end conversation

Result: 0 wasted turns. Detection is instant, no LLM cost.

### Gap 2 — Intent handoff failure

**Vera's problem:** When a merchant says "I want to join" or "How do I add an offer?", Vera reverts to qualification questions instead of executing the action.

**Our fix:** `intent.py` runs a two-stage classifier on every incoming reply:
1. **Keyword fast-path** (zero latency): exact phrase matching for JOIN_INTENT, OFFER_HELP, COMPLAINT, POSITIVE_SIGNAL
2. **LLM fallback** (for ambiguous cases): routes to OpenRouter only when keywords don't match

Intent routing in `main.py`:
- `JOIN_INTENT` → skip all qualification, go straight to onboarding ("Next step: I'll confirm your business details and proceed")
- `OFFER_HELP` → ask for service+price only ("Share service + price, I'll draft the full message")
- `COMPLAINT` → end conversation immediately
- `POSITIVE_SIGNAL` → advance to execution ("Shall I draft the final message now?")

### Gap 3 — Generic copy

**Vera's problem:** "10% off today!" doesn't engage Indian merchants. Generic discounts score low because they have no specificity anchor.

**Our fix:** Every message must contain ONE verifiable anchor from:
- A real research citation: "JIDA Oct 2026 p.14 — 3-month recall cuts caries 38% (n=2,100)"
- A compliance deadline: "DCI circular 2026-11-04: IOPA dose drops to 1.0 mSv on Dec 15"
- Merchant's actual numbers: "calls dropped 50% this week (4 vs baseline 12)"
- Customer's exact data: "your cleaning was 12 May — next due 12 Nov. Slots: Wed 5 Nov 6pm or Thu 6 Nov 5pm"

The compose prompt resolves the trigger's `top_item_id` to the full digest entry (title + source + trial_n + summary) before sending to the LLM. This is the single biggest specificity driver.

### Gap 4 — Low engagement frequency

**Vera's problem:** 1× functional nudge per week. Not enough to achieve 3-5× engagement.

**Our fix:** Diversified trigger portfolio. The tick handler processes triggers by urgency (1-5) and covers:
- Performance spikes/dips (urgency 4-5)
- Compliance deadlines (urgency 4-5)
- Customer recall due (urgency 3-4)
- Research digests (urgency 2)
- Festival/seasonal (urgency 1-2)
- Curiosity hooks (urgency 1-2)

Each trigger category produces a different message type, so the same merchant can receive research, compliance, and recall messages across different ticks without feeling spammy. Suppression keys prevent re-sending the same message.

---

## What we found about engagement scores

We ran the judge simulator against ~20 messages across 5 trigger types and found clear patterns in what scores 9/10 vs 6/10 on engagement.

### The 3-step structure that scores 9/10

```
[Specific finding with real number/citation]
→ [What this means for THIS merchant right now — the cost of inaction]
→ [Sharp CTA with time anchor]
```

**6/10 (passive):** "JIDA Oct 2026 shows fluoride recall cuts caries 38%. Shall I draft a message?"

**9/10 (compulsive):** "JIDA Oct 2026 p.14: 3-month recall cuts caries 38% (n=2,100). Your 124 high-risk patients are still on 6-month — each faces higher recurrence right now. Update recall this week?"

The difference:
| Element | 6/10 version | 9/10 version |
|---|---|---|
| Specificity | "38%" | "38%, n=2,100, p.14" |
| Loss framing | absent | "each faces higher recurrence now" |
| Time anchor | absent | "this week?" |
| CTA type | "shall I draft?" | "Update recall this week?" |

### What actually drives each scoring dimension

| Dimension | Biggest driver | Common mistake |
|---|---|---|
| Specificity | Digest citations with source + n= | Generic "studies show" phrases |
| Category Fit | Using category-specific vocab + salutation | Wrong tone for vertical (clinical ≠ energetic) |
| Merchant Fit | Customer name FIRST on customer messages | Opening with merchant name on customer-facing messages |
| Decision Quality | Pick ONE signal, execute it precisely | Mixing CTR data + trigger data in same message |
| Engagement | Loss framing + time anchor + yes/no CTA | "Let me know if interested" |

### The customer name bug

The friend's bot scored 8/10 merchant fit (vs 9/10 on everything else) because it opened customer-facing messages with the merchant's name ("Meera") instead of the customer's name.

Our fix: the system prompt explicitly says "When customer context is provided, open with the customer's first name, NOT the merchant's name." The user prompt also ends with this instruction. Hindi-English code-mix is triggered by `language_pref: "hi-en mix"` in the customer context.

Real output for Priya (customer, hi-en pref):
> "Priya, aapki 6-month cleaning 12 May ko thi — ab 12 Nov due hai. Miss karne se plaque buildup ho sakta hai. Wed 5 Nov 6pm ya Thu 6 Nov 5pm mein se kaunsa confirm karein?"

### Anti-hallucination strategy

The LLM (even good ones) will fabricate data when given a vague trigger. We found that for the IPL match trigger (`DC vs MI, Arun Jaitley, 7:30pm`), the model invented "magicpin Apr 2026 data shows weeknight orders spike" — which doesn't exist in context.

Fix: extract trigger payload into a flat bullet list ("TRIGGER PAYLOAD FACTS — you MUST use at least one of these verbatim") and explicitly skip fields that aren't human-readable (`top_item_id`, `merchant_last_message`, `alert_id`, `intent_topic`). Also skip boolean fields that would appear literally as "verified: False".

---

## Technical decisions

### Why OpenRouter over direct Groq/Gemini

Original plan used Groq (llama-3.3-70b) + Gemini (2.5-pro) as fallback. Both returned 403 errors during testing. OpenRouter is an aggregator that routes to multiple providers — if one is rate-limited, it automatically routes elsewhere. Same OpenAI-compatible API, one key.

### Why 1 trigger per tick

The judge simulator has a 15-second timeout per tick call. At ~10s per LLM call, we can only process 1 trigger per tick safely. The real magicpin judge has a 30-second budget, which would allow 2-3 triggers — but we optimized for the simulator constraint.

The upside: we always compose for the **highest urgency** trigger (sorted descending). This means the judge sees the most impactful messages first.

### Why shorter messages win

Messages under 220 chars consistently outscored 300+ char messages on engagement. WhatsApp readability drops sharply past 250 chars. The model is instructed to target 150-220 chars — one insight, one ask.

### Offline fallback

If both OpenRouter models fail (rate limits, network issues), `compose.py` has a deterministic local fallback that uses templates with merchant data. This ensures the bot never returns empty actions even without an API connection.
