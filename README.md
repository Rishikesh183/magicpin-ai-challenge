# Vera Bot — magicpin AI Challenge

A stateful merchant engagement bot that outperforms magicpin's production Vera on WhatsApp conversation quality. Built for the [magicpin AI Challenge](https://magicpin.com/vera/ai-challenge).

## What it does

The bot receives merchant/customer/trigger context from magicpin's judge harness and composes high-compulsion WhatsApp messages that make merchants reply. It handles full multi-turn conversations, detects auto-replies, routes merchant intent, and adapts to new context mid-conversation.

**Core loop:**
```
context push → tick (compose message) → reply (handle merchant response) → repeat
```

## Architecture

```
main.py        — FastAPI app, all 5 endpoints
compose.py     — 4-context message composer (calls OpenRouter LLM)
intent.py      — Merchant intent classifier (keyword fast-path + LLM fallback)
autoreply.py   — WhatsApp auto-reply detector (regex + timing heuristics)
store.py       — In-memory context store (idempotent, thread-safe)
```

The composer builds every message from four layers:
1. **Category** — voice, offer catalog, digest (research/compliance), peer stats
2. **Merchant** — performance data, signals, conversation history
3. **Trigger** — the specific event that prompted this message
4. **Customer** — per-customer state (for recall/appointment messages)

## Quick start

**1. Install dependencies**
```bash
pip install -r requirements.txt
```

**2. Set your OpenRouter API key**

Create `.env`:
```
OPENROUTER_API_KEY=sk-or-v1-...
```
Get a free key at [openrouter.ai](https://openrouter.ai).

**3. Run the bot**
```bash
uvicorn main:app --host 0.0.0.0 --port 8080 --reload
```

**4. Verify it's running**
```bash
curl http://localhost:8080/v1/healthz
```

## Test locally with the judge simulator

```bash
# Set simulator config in .env
LLM_PROVIDER=openrouter
LLM_API_KEY=sk-or-v1-...
LLM_MODEL=openai/gpt-oss-120b:free
BOT_URL=http://localhost:8080

# Run all scenarios (auto-reply, intent, hostile)
python judge_simulator.py

# Run full scored evaluation
TEST_SCENARIO=full_evaluation PYTHONIOENCODING=utf-8 python judge_simulator.py
```

## API endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/v1/healthz` | GET | Liveness probe — returns uptime and context counts |
| `/v1/metadata` | GET | Bot identity — team name, model, approach |
| `/v1/context` | POST | Receive category/merchant/customer/trigger context |
| `/v1/tick` | POST | Periodic wake-up — bot decides what to send |
| `/v1/reply` | POST | Receive a merchant/customer reply, return next action |

### `/v1/context` request
```json
{
  "scope": "merchant",
  "context_id": "m_001_drmeera_dentist_delhi",
  "version": 1,
  "payload": { ... },
  "delivered_at": "2026-04-26T10:00:00Z"
}
```

### `/v1/tick` response
```json
{
  "actions": [{
    "conversation_id": "conv_m001_trg001",
    "merchant_id": "m_001_drmeera_dentist_delhi",
    "body": "Dr. Meera, JIDA Oct 2026 p.14: 3-month fluoride recall cuts caries 38% (n=2,100). Your 124 high-risk patients are still on 6-month — each faces higher recurrence now. Update recall this week?",
    "cta": "yes_no",
    "suppression_key": "research:dentists:2026-W17",
    "rationale": "JIDA trial + merchant's 124 high_risk_adult_cohort; loss framing + time anchor"
  }]
}
```

### `/v1/reply` response
```json
{ "action": "send", "body": "...", "cta": "yes_no", "rationale": "..." }
{ "action": "wait", "wait_seconds": 14400, "rationale": "..." }
{ "action": "end", "rationale": "..." }
```

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `OPENROUTER_API_KEY` | required | Your OpenRouter API key |
| `OPENROUTER_COMPOSE_MODEL` | `openai/gpt-oss-120b:free` | Model for message composition |
| `OPENROUTER_COMPOSE_FALLBACK` | `nvidia/nemotron-3-super-120b-a12b:free` | Fallback compose model |
| `OPENROUTER_INTENT_MODEL` | `nvidia/nemotron-3-super-120b-a12b:free` | Model for intent classification |
| `OPENROUTER_INTENT_FALLBACK` | `openai/gpt-oss-120b:free` | Fallback intent model |

## Deployment

### Railway (recommended)
```bash
# Install Railway CLI
npm i -g @railway/cli

railway login
railway new vera-bot
railway up
railway open   # get public HTTPS URL
```

Set `OPENROUTER_API_KEY` in Railway dashboard under Variables.

### Fly.io (free, no sleep)
```bash
fly launch
fly secrets set OPENROUTER_API_KEY=sk-or-v1-...
fly deploy
```

The `Procfile` is already configured:
```
web: uvicorn main:app --host 0.0.0.0 --port $PORT
```

## Scoring (what the judge measures)

| Dimension | What wins |
|---|---|
| Specificity | Real citations (JIDA p.14, n=2,100), exact numbers, dates |
| Category Fit | Clinical tone for dentists, Dr. prefix, no taboo words |
| Merchant Fit | Customer name first on customer messages, Hindi-English mix |
| Decision Quality | One signal chosen and executed precisely |
| Engagement | Loss framing + time anchor + commitment CTA |
