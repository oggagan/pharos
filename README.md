# Pharos

**A non-clinical, multi-agent AI front desk for UK community pharmacies.** Patients chat in plain
English to book appointments and vaccinations, order repeat prescriptions, check stock and opening
hours, and ask about services. A router triages every message to a specialist agent and escalates
anything clinical to a pharmacist. It never diagnoses, and safety is enforced in code, not just
prompts.

> Live demo: **https://demo.pharos.oggagan.co.in** &nbsp;|&nbsp; Landing: **https://pharos.oggagan.co.in**
> The demo uses synthetic data only and is not connected to a real pharmacy.

![Pharos chat demo](screenshots/demo.png)

## Why

UK community pharmacies are overwhelmed with routine calls. A safe assistant has to do the boring
things well (bookings, repeats, hours) while refusing to give medical advice. Pharos is built around
that constraint: the non-clinical boundary is a hard, code-level guardrail, not a polite request to
the model.

## What it does

- **Guided menu + free chat** - book an appointment / vaccination (collects name, DOB with confirm,
  phone, address, reason, preferred time), order a repeat, request a callback, or just ask anything.
- **Conversational booking** - "I'd like to book for a sore throat" hands off to a deterministic
  intake flow that actually creates the appointment (no hallucinated confirmations).
- **NHS Pharmacy First navigation** - explains the conditions and helps book an in-person
  assessment, without ever assessing symptoms.
- **RAG over pharmacy policies** - answers FAQ from a knowledge base instead of inventing facts.
- **Returning-user memory** - logged-in patients are greeted by name and the assistant is seeded
  with a recap of their history, so it remembers them across sessions.
- **Admin dashboard** - conversations, booked appointments, AI summaries, work notes / status,
  filters, and CSV export.

## Safety (the differentiator)

Defence in depth, all in code:

- **Input rails** - prompt-injection / jailbreak patterns, length caps.
- **Clinical + emergency classifier** - runs on every turn (including mid-booking). Emergencies
  ("chest pain", "can't breathe") short-circuit to a 999 / 111 message; clinical questions route to
  a pharmacist handoff. The model is never given the chance to answer them.
- **Output rails** - block diagnosis / dosing phrasing before it reaches the user.
- **Public-demo protection** - per-session + global rate limits and a daily LLM cost cap.

## Architecture

```mermaid
flowchart LR
    U[User message] --> G[guard_in<br/>input + emergency/clinical rails]
    G -->|blocked / emergency| F[finalize]
    G -->|clinical| H[handoff to pharmacist]
    G -->|ok| R[router]
    R --> S1[repeat_rx]
    R --> S2[pharmacy_first]
    R --> S3[stock_hours]
    R --> S4[otc_faq]
    S1 & S2 & S3 & S4 --> T[(tools + RAG)]
    S1 & S2 & S3 & S4 --> F
    H --> F
    F --> O[output rail + reply]
```

- `PharosState` flows through a LangGraph `StateGraph`; the router classifies in context of the
  recent turns so follow-ups ("yes", "9am") stay on topic.
- Dependencies (model factory, tools, classifiers) are injected via a `Deps` dataclass, so every
  node is unit-testable with a fake model.
- Multi-turn memory uses a **persistent SQLite checkpointer**, so a deploy or restart does not wipe
  live conversations.
- A separate deterministic state machine drives intake / booking (no LLM), so collected data and
  confirmations are reliable.

## Stack

- **Orchestration:** LangGraph 1.x + LangChain (provider-agnostic: DeepSeek by default, Claude via a
  config swap)
- **API:** FastAPI + Server-Sent Events streaming
- **Memory:** LangGraph `AsyncSqliteSaver` checkpointer
- **Auth:** AWS Cognito (email signup / verify / login, JWT verified via JWKS)
- **Store:** SQLite (conversations + appointments) for the admin dashboard
- **UI:** single-page chat app (streaming bubbles, sidebar history, menu flows) in the Pharos design
  language; admin dashboard with Chart.js
- **Quality:** pytest graph/guardrail tests with a fake model + a conversation eval harness
- Synthetic data only, never real patient PII

## Quickstart

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env        # add DEEPSEEK_API_KEY
uvicorn app.main:app --reload     # http://127.0.0.1:8000  (serves the web UI too)
```

```bash
pytest               # deterministic graph + guardrail tests (no live LLM)
python -m evals.run  # routing / escalation / injection evals -> scorecard.md
```

## Layout

```
backend/app/
  core/        provider-agnostic LLM client, cost meter, observability
  tools/       synthetic pharmacy data access + RAG retriever (pure functions)
  guardrails/  input / clinical / output rails + rate limiting
  graph/       LangGraph state, deps, build (orchestration only)
  agents/      router + specialist prompts/nodes
  api/         FastAPI routes (SSE chat, admin)
backend/evals/ eval scenarios + scorecard
backend/tests/ deterministic tests (fake model)
web/           chat UI + admin dashboard
```

## Scope and disclaimer

Pharos is a non-clinical assistant and a demo. It is not a medical device, is not affiliated with
the NHS, and does not provide medical advice. Anything clinical is escalated to a pharmacist.
