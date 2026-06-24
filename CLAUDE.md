# Pharos - working agreements

Non-clinical, multi-agent pharmacy assistant on LangGraph. This is a public demo + product MVP:
patients chat with it; it answers routine questions and escalates anything clinical to a pharmacist.

## Module boundaries
- `backend/app/core` - provider-agnostic LLM client, cost meter, observability. No business logic.
- `backend/app/tools` - pharmacy data access (SYNTHETIC). Pure functions, no LLM calls.
- `backend/app/guardrails` - input / clinical / output rails + rate limit. Safety lives here.
- `backend/app/graph` - LangGraph state, deps, build. Orchestration only.
- `backend/app/agents` - per-specialist prompts + node logic (router + 5 specialists + handoff).
- `backend/app/api` - FastAPI routes (SSE chat).
- `web/` - ChatGPT/Claude-style chat UI in the landing's design language.

## Conventions
- Python 3.12. Inject dependencies via `Deps` (no globals) so agents/guardrails are unit-testable.
- Non-clinical scope is enforced in guardrail CODE, not just prompts. Never diagnose; escalate.
- SYNTHETIC data only - never real patient PII.
- Latest LangGraph 1.x APIs only. No deprecated patterns.
- Reuse patterns from ../../agentic-srecopilot (llm_client, Deps graph, SSE, cost, evals).
- Commits: conventional, minimal, NO em-dashes, no AI attribution.
- `docs/` is local only (gitignored).

## Do not modify from here
- The landing page (`../landing`) or `../waitlist-service`.

## Run
- `cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt`
- `uvicorn app.main:app --reload` then `curl localhost:8000/health`
- Tests: `pytest`   Evals: `python -m evals.run`
