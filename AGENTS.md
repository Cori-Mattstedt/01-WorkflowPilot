# AGENTS.md — WorkflowPilot project rules

This file is the persistent contract for anyone (human or AI agent) working on WorkflowPilot.
Read it before changing code. Keep it current when rules or acceptance criteria change.

## 1. What this project is

WorkflowPilot is a portfolio-quality demo of an AI-assisted business workflow:

> incoming business request → local LLM extraction (Ollama) → schema validation →
> human review / correction → explicit approval → mock CRM/ticketing API action → audit log

The company **19-AI-89** and every request, person, and email address in the project are
**fictional**. No proprietary data or real customer information may ever be added.

Roles: the repository owner is product owner and architect. AI agents act as implementation
specialists and must keep the code understandable, testable, and maintainable.

## 2. Hard rules

1. **Standalone project.** Do not read, import from, or modify any other project.
2. **Human approval gate.** No consequential external action (CRM write, outbound message, etc.)
   may execute without an explicit user approval request (`confirm: true`) recorded in the audit log.
3. **AI output is untrusted.** Every model response is parsed and validated against the
   Pydantic schema in `backend/app/schemas.py`. Invalid output is never acted on.
4. **Be honest about what is real.** Real: Ollama inference, schema validation, SQLite persistence,
   audit log. Simulated: the mock CRM/ticketing API and the sample data. The UI and README must
   label these clearly. Never describe simulated behaviour as a real integration.
5. **No secrets in git.** Configuration comes from environment variables (`.env`, see `.env.example`).
   `.env` is git-ignored.
6. **Keep it simple.** No authentication system, cloud infrastructure, ORMs, state libraries,
   UI kits, or other dependencies unless the product owner approves them.
   Current runtime deps: backend `fastapi`, `uvicorn`, `httpx`, `pydantic`; frontend `react`, `react-dom`.
   Approved dev-only tooling: `@playwright/test` (portfolio demonstration, approved 2026-12-01).
   Approved media tooling (isolated `tools/narration/.venv`, never an application dependency):
   the narration pipeline in `tools/narration/requirements-lock.txt` (Kokoro TTS, approved 2026-12-01).
7. **Small, verifiable milestones.** Implement one milestone at a time (see `docs/FEATURE_PLAN.md`),
   run the tests, and report actual results. Never claim something works without verifying it.
8. **Track gaps.** Keep `docs/STATUS.md` (incomplete features and known limitations) up to date.

## 3. Repository layout

```
AGENTS.md              this file
README.md              install, run, demo walkthrough
.env.example           documented configuration
docs/
  ARCHITECTURE.md      components, data flow, diagram
  FEATURE_PLAN.md      milestones + acceptance criteria
  STATUS.md            what works, what is incomplete, known limitations
  DEMO.md              how the recorded demonstration is produced and verified
  media/               demo video, screenshots, narration, storyboard, evidence (generated)
  audits/              independent audit reports (never edit them)
backend/               FastAPI + SQLite + Ollama client + mock CRM
  app/
    main.py            app factory, router wiring
    config.py          env-driven settings
    db.py              SQLite schema + connection helper
    schemas.py         Pydantic models (extraction schema lives here)
    sample_data.py     fictional 19-AI-89 requests
    services/          llm.py, extraction.py, crm_client.py, audit.py, workflow.py
    routers/           requests.py, audit.py, system.py
    mock_crm/          separate FastAPI sub-app = simulated CRM/ticketing API
  tests/               pytest suite (no Ollama needed; LLM is faked)
frontend/              React + Vite + TypeScript dashboard
  src/
    api.ts, types.ts   typed API client
    components/, views/
frontend/scripts/      demo.mjs (Playwright demonstration), check_media.mjs (video verification)
backend/scripts/       try_extraction.py (real-model check), demo_server.py (isolated demo server)
tools/narration/       narration pipeline for the portfolio video (media tooling only)
docs/index.html        static GitHub Pages showcase (+ showcase.css), staged by scripts/showcase.py
scripts/               start/test helpers for Windows (PowerShell), showcase.py (stage/preview Pages)
```

## 4. Engineering conventions

- Backend: Python 3.11+, type hints everywhere, Pydantic v2 models for all API I/O.
  SQLite via the standard library `sqlite3` module; schema in `db.py`.
- Request status machine (only these transitions are allowed):
  `new → extracting → needs_review | extraction_failed`;
  `extraction_failed → extracting`; `needs_review → extracting` (re-run);
  `needs_review → approved → completed | action_failed`; `action_failed → completed | action_failed` (retry);
  `new | needs_review | extraction_failed → rejected`.
  These transitions live in `TRANSITIONS` (`backend/app/services/workflow.py`). A test parses
  this bullet and fails if code and this file disagree, so change both together.
- Every state change writes an `audit_events` row (actor = `system` | `ai` | `user` | `crm`).
- Human-approved data is authoritative. After approval, urgency, type and due date come from the
  review, never from the AI extraction. Only the reviewer sets due dates; they are never inferred
  from other dates.
- External responses (Ollama, CRM) are untrusted. Validate them and turn surprises into
  controlled, audited failures. A request must never be left stuck in an in-progress state.
- CRM writes carry an `Idempotency-Key` so retries can never create duplicate records.
- Frontend: function components + hooks, no global state library, plain CSS in `src/styles.css`.
- Tests: `pytest` for backend, `vitest` + Testing Library for frontend. Every bug fix gets a test.

## 5. Definition of done (applies to every change)

- [ ] Backend tests pass: `cd backend; python -m pytest`
- [ ] Frontend tests pass: `cd frontend; npm test`
- [ ] Frontend type-checks and builds: `cd frontend; npm run build`
- [ ] Behaviour verified in the running app if it is user-visible
- [ ] `docs/STATUS.md` updated (new limitations, completed items)
- [ ] Simulated vs real behaviour still clearly labelled

## 6. Global acceptance criteria (product level)

See `docs/FEATURE_PLAN.md` for per-milestone criteria. At product level:

1. A reviewer can install and start the app with the documented commands on Windows.
2. 15–20 fictional 19-AI-89 requests are visible in a dashboard clearly labelled as demo data.
3. Clicking "Run AI extraction" calls a local Ollama model and shows structured fields:
   customer, request type, urgency, dates, required actions, missing details.
4. Model output that is not valid JSON or does not match the schema is rejected, retried once,
   and then surfaced as a failure — never silently accepted.
5. A human can edit any extracted field, then approve (with explicit confirmation) or reject.
6. Approval creates a task in the mock CRM via its documented HTTP API; the record id is shown.
7. A failed CRM call leaves the request in `action_failed`, is logged, and can be retried safely
   without duplicates.
8. A webhook endpoint accepts new requests and ignores duplicate deliveries (same event id).
9. Every step appears in the audit history with timestamp, actor, and details.
