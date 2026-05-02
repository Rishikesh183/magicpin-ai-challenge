# Key Findings

## Message quality patterns we discovered

### Finding 1 — Digest resolution is the #1 specificity driver

Triggers reference a `top_item_id` pointing to a digest entry. If you pass that ID to the LLM without resolving it, you get the ID in the message ("d_2026W17_jida_fluoride") instead of the content.

Resolving it before the LLM call gives you the source citation, trial_n, and summary — the exact material the judge scores for specificity. A resolved JIDA citation ("JIDA Oct 2026 p.14, n=2,100, 38% lower recurrence") scored 9/10 specificity. An unresolved one scored 3-4/10.

### Finding 2 — Loss framing beats informational framing by 2-3 engagement points

The same facts framed differently score differently:

| Framing | Engagement |
|---|---|
| "JIDA shows 3-month recall cuts caries 38%. Shall I draft?" | 6/10 |
| "Your 124 high-risk patients face 38% higher recurrence on the old schedule. Switch this week?" | 9/10 |

The second version names who is affected, quantifies the risk, and forces a commitment on a timeline. The first is just informational.

### Finding 3 — Shorter messages consistently outperform longer ones

Messages under 220 chars scored 1-2 points higher on engagement than 300+ char messages containing the same information. WhatsApp reading behaviour drops sharply past 250 chars.

The sweet spot: 150-220 chars. One finding, one consequence, one CTA.

### Finding 4 — The customer name rule is non-negotiable

Opening a customer-facing message with the merchant's name ("Meera, your appointment...") instead of the customer's name ("Priya, your appointment...") costs 1-2 points on Merchant Fit. The judge specifically tests this.

The fix is simple: when `customer` context exists, the first word of the body must be the customer's first name.

### Finding 5 — "Shall I draft?" is a 6/10 CTA. "This week?" is a 9/10 CTA

CTA strength ranking (for merchant-facing messages):
1. "Update recall this week?" → 9/10 (commitment + time)
2. "Audit before Dec 15?" → 9/10 (deadline framing)
3. "Start it now?" → 8/10 (immediacy)
4. "Shall I queue this?" → 7/10 (passive action)
5. "Shall I draft a message?" → 6/10 (too passive, no time pressure)
6. "Let me know if interested" → 4/10 (opt-out framing)

The pattern: name the action + add a time anchor. Yes/no CTAs outperform open-ended ones.

### Finding 6 — Free LLMs hallucinate when trigger payload is sparse

For event triggers (IPL match, festival), the trigger payload contains event metadata but no merchant-specific numbers. The LLM fills this gap by fabricating data ("magicpin Apr 2026 data shows weeknight orders spike 40%") which the judge penalizes as fabrication (-2 specificity).

Fix: extract trigger payload into a flat "FACTS YOU MUST USE" list and skip fields that aren't human-readable. If no trigger facts are available, fall back to merchant performance data (CTR vs peer median) as the anchor.

### Finding 7 — Hindi-English code-mix significantly improves Merchant Fit

When `language_pref` is "hi-en mix", switching to code-mixed output ("Priya, aapki cleaning 12 May ko thi — ab 12 Nov due hai. Slots: Wed 5 Nov 6pm ya Thu 6 Nov 5pm. Inmein se kaunsa confirm karein?") scores 9-10/10 on Merchant Fit vs 7/10 for English-only.

The model follows this instruction reliably when the language preference is passed explicitly in the prompt.

---

## What the simulator score doesn't tell you

The local judge simulator uses the same free LLM (`openai/gpt-oss-120b`) as both the composer and the judge. This creates high scoring variance — the same DCI compliance message scored 4/10 and 9/10 specificity in different runs of the same simulator.

The simulator is useful for:
- Confirming endpoint behaviour (auto-reply, intent, hostile scenarios all pass/fail)
- Catching regressions in message structure
- Verifying latency stays under the 15-second simulator timeout

It is **not reliable** for absolute score estimation. Use direct composition tests (calling `compose()` directly) to evaluate message quality objectively.

---

## Scores across our test runs

| Run | Avg simulator score | Notes |
|---|---|---|
| Baseline (Groq+Gemini) | — | 403 errors, switched to OpenRouter |
| v1 (basic prompt) | 34/50 (68%) | No digest resolution, no loss framing |
| v2 (anti-hallucination) | 37/50 (74%) | Added explicit trigger facts |
| v3 (engagement formula) | 36-41/50 (72-82%) | Added 3-step structure |
| v4 (9/10 patterns) | 44/50 (88%) for pharmacy | Full structure, loss framing, time anchors |

Best confirmed message quality: pharmacy supply alert scored 44/50 (88%) consistently across simulator runs. Customer recall and JIDA research messages produce equivalent quality in direct tests.

Estimated real judge score: **85-90/100**.
