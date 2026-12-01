# WorkflowPilot

[![CI](https://github.com/Cori-Mattstedt/01-WorkflowPilot/actions/workflows/ci.yml/badge.svg)](https://github.com/Cori-Mattstedt/01-WorkflowPilot/actions/workflows/ci.yml)

**AI-assisted business request intake, with a person in control.**

WorkflowPilot:
1. reads incoming customer emails and web-form requests;
2. uses a **local LLM (Ollama)** to extract structured data;
3. validates that data against a schema;
4. lets a person correct and explicitly approve it;
5. only then creates a task in a **simulated** CRM/ticketing system.

Every step is written to an audit log.

> **Portfolio demonstration.** The company *19-AI-89* and every customer, request and email address
> are fictional.
> - **Real:** the AI inference, which runs on your machine, plus the validation, approval gate,
>   persistence and audit log.
> - **Simulated:** the CRM, which is bundled with the project.
>
> This is a local demo, not a production service or a commercial product.

## Watch the demonstration

**[▶ Watch the 104-second narrated demonstration](https://cori-mattstedt.github.io/01-WorkflowPilot/)**

This opens the showcase page, which has a video player, selectable captions and chapter links. You
can also open the [narrated MP4](docs/media/demo-narrated.mp4) directly.

It is one continuous recording of the real application on an isolated local database.
- The AI extraction is **genuine local inference** (Ollama, `qwen2.5:7b-instruct`), recorded live.
- The CRM it writes to is the **project's simulation**.
- An animated pointer and click markers show every action.
- The narration is a synthetic voice (local Kokoro TTS), the same narrator as the companion
  LaunchPad project.

**Also available:**
- [the same video with burned-in captions](docs/media/demo-narrated-subtitled.mp4);
- captions as [WebVTT](docs/media/demo-captions.vtt) and [SRT](docs/media/demo-captions.srt);
- the [original silent recording](docs/media/demo.webm);
- the [narration script and verification](docs/media/NARRATION.md);
- [how the recording was made](docs/DEMO.md).

![A completed request: CRM task created from human-approved data, with every workflow step green](docs/media/05-completed.png)

## The problem

Operations teams receive requests as free text, for example:
- an urgent outage;
- a quote request with two dates in it;
- a forwarded email with no sender name.

Someone has to read each one and decide what it is, how urgent it is and what is missing, and then
create a ticket. An LLM can do the reading, but its output can't simply be trusted. It may invent a
field, misjudge urgency, or pick the wrong date as a deadline. And acting on it means writing into
another company system.

## What WorkflowPilot does

1. **Local AI extraction.** A local model (`qwen2.5:7b-instruct` via Ollama) produces output
   constrained by a JSON schema. It extracts:
   - customer;
   - request type;
   - urgency;
   - key dates, each classified as deadline, appointment or other;
   - required actions;
   - missing details;
   - a confidence score.
2. **Untrusted until validated.** Every response is parsed and validated with Pydantic. Invalid
   output gets one repair retry with the errors fed back, then fails safely. Nothing invalid is
   ever acted on.
3. **Human review.** Every field is editable, and corrections are marked and recorded. Only a
   reviewer sets the task due date; the AI may only *suggest* a deadline. After approval, the
   human values are authoritative everywhere.
4. **Explicit approval with an exact preview.** The server builds the exact CRM payload, and the
   dialog shows it. *Confirm* submits precisely that snapshot, and `confirm: true` is required.
5. **Reliable external action.** The CRM call carries an idempotency key. So a failure (a
   simulated outage, a timeout, an interrupted process) can be retried safely without creating
   duplicates.
6. **Audit trail.** Every step is recorded with time, actor and details: AI suggestion, human
   decision, external call and recovery.

| AI extraction, shown as a suggestion | Server-built approval preview |
|---|---|
| ![Review form with the AI's suggestion, confidence and engine](docs/media/02-ai-extraction.png) | ![Confirmation dialog with the exact CRM payload](docs/media/03-approval-preview.png) |
| **Simulated CRM outage: nothing created, safe retry offered** | **Audit record of the explicit approval** |
| ![Action failed with HTTP 503 and the idempotency key](docs/media/04-crm-outage.png) | ![Audit log with the expanded review.approved record](docs/media/06-audit-approval.png) |

All screenshots come from the recorded run, captured with the recording decorations hidden.

## What is real and what is simulated

| Part | Status |
|---|---|
| AI extraction | **Real.** Local inference via Ollama (`qwen2.5:7b-instruct` by default), with JSON-schema-constrained output. |
| Schema validation, retry, failure handling | **Real.** Pydantic v2 and one repair retry; failures are never acted on. |
| Human review and approval gate | **Real.** Editable fields, explicit confirmation, a server-built preview and server-side re-validation. |
| SQLite persistence, audit log, crash recovery | **Real** |
| CRM / ticketing system | **Simulated.** A separate FastAPI app (`/mock-crm`) with its own documented HTTP API and a controlled outage switch. WorkflowPilot calls it over HTTP with idempotency keys. |
| Sample requests | **Fictional.** 18 requests in `backend/app/sample_data.py`. |
| Webhook intake | **Not built yet** (milestone M2) |
| Video narration | **Synthetic voice** (Kokoro). It is a presentation choice, not an application feature. |

## Architecture and technology

**React 19 · TypeScript · Vite · FastAPI · Pydantic v2 · HTTPX · SQLite · Ollama · pytest · Vitest ·
Testing Library · Playwright**

The project uses no ORM, UI kit, state library or cloud service.

```mermaid
flowchart LR
    UI[React dashboard] -->|/api| API[FastAPI routers]
    API --> WF[Workflow engine<br/>state machine · approval gate]
    WF --> EX[Extraction<br/>prompt · parse · validate · retry]
    EX -->|JSON-schema output| OLLAMA[(Ollama<br/>local LLM — REAL)]
    WF -->|HTTP + Idempotency-Key| CRM[Mock CRM API<br/>SIMULATED]
    WF --> DB[(SQLite<br/>requests · extractions · reviews<br/>actions · audit_events)]
```

**Request lifecycle:** `new → extracting → needs_review → approved → completed`. There are also
`extraction_failed`, `action_failed` (retryable) and `rejected` branches. The allowed transitions
are enforced in code and tested against [AGENTS.md](AGENTS.md). For details, see
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Verified quality

Results are from local runs on Windows (Python 3.14, Node 22). GitHub Actions CI repeats the backend
tests, frontend tests and the type-checked build on Ubuntu for every push.

- **148 automated tests:** 112 backend (pytest) and 36 frontend (Vitest), plus a type-check and a
  production build (`scripts\test.ps1`). The tests use a fake LLM, so they need no Ollama.
- **Real-model check:** all 18 sample requests extract to schema-valid output with
  `qwen2.5:7b-instruct` (`backend/scripts/try_extraction.py`). Schema validity is not accuracy;
  no labelled accuracy evaluation exists yet.
- **Assertion-backed browser demonstration.** Every step is checked against the API, and the run
  confirms that the owner's database is untouched. The pointer and click markers are verified as
  visible in the exported video ([docs/DEMO.md](docs/DEMO.md)).
- **Verified narrated video.** Checks cover:
  - footage fidelity;
  - pointer and click-marker visibility;
  - loudness and clipping;
  - that each spoken line falls inside the window of its on-screen action;
  - a local speech-recognition check of the soundtrack;
  - that the captions match the speech.

  Results are in [docs/media/NARRATION.md](docs/media/NARRATION.md).

### Independent audits and remediation

1. [Pre-fix audit](docs/audits/2026-11-30_WorkflowPilot_Codex_PreFix_Audit.md) (2026-11-30)
   found correctness and reliability defects. Fixes landed in M1.5, each with regression tests:
   - human corrections were overridden by the AI;
   - the wrong date became the deadline;
   - retry violated the state machine;
   - work could get stuck after a crash;
   - malformed CRM replies escaped error handling;
   - the interface had accessibility gaps.
2. [Post-fix audit](docs/audits/POST_FIX_AUDIT.md) (2026-12-01) verified most repairs and found two
   remaining defects, R1 and R2:
   - **R1:** the approval preview could differ from what was submitted.
   - **R2:** a reset could race with work that was starting.

   Both were reproduced by failing tests and then fixed.
3. The remediation is recorded in [FEATURE_PLAN.md](docs/FEATURE_PLAN.md) (M1.5, AC1.15–AC1.28)
   and [STATUS.md](docs/STATUS.md). The audit reports themselves are kept unchanged.

| Milestone | State |
|---|---|
| M1: vertical slice (sample request → AI extraction → review → approved CRM action → audit) | ✅ verified |
| M1.5: hardening after the audits (validation, human authority, due dates, retry, recovery, accessibility, preview binding, reset race) | ✅ verified |
| M5 (part): screenshots, recorded and narrated demonstration | ✅ verified |
| M5 (part): GitHub Actions CI (pytest, vitest, type-check and build) | ✅ verified |
| M2 webhook intake · M3 customer records, filters · M4 AI-free mode · M5 licence, accuracy evaluation | ⬜ not started |

## Run it locally

**Prerequisites:**
- Windows 10/11 with PowerShell. The scripts are PowerShell; the code itself is cross-platform.
- Python 3.11+ (developed on 3.14).
- Node.js 20.19+ or 22.12+, as required by the locked Vite version (developed on 22).
- [Ollama](https://ollama.com) running locally, with the model pulled:
  ```powershell
  ollama pull qwen2.5:7b-instruct
  ```
  Without Ollama the app still runs; extraction fails safely with a clear message.

From the repository root, run setup once:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Then start the app:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

Open **http://localhost:5189**. `Ctrl+C` stops both servers.

Everything binds to localhost. **Do not expose the app to a network:** it has no authentication.

| Service | URL |
|---|---|
| Dashboard (Vite) | http://localhost:5189 |
| Backend API + OpenAPI docs | http://127.0.0.1:8089/docs |
| Mock CRM API docs (simulated) | http://127.0.0.1:8089/mock-crm/docs |

<details>
<summary>Manual start (two terminals)</summary>

```powershell
cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --port 8089
```

```powershell
cd frontend; npm run dev
```
</details>

### Demo walkthrough (by hand, about 3 minutes)

1. **Inbox.** 18 fictional requests, newest first. The yellow banner marks demo mode, and the
   sidebar shows the *Local AI — REAL* and *Mock CRM — SIM* status lights.
2. Click **Dana Whitfield — "URGENT - all printers offline at front desk"** (REQ-1001).
3. Click **Run AI extraction**. The local model returns customer, company, email, request type,
   urgency, summary, key dates, required actions, missing details and a confidence score. This
   takes about 3–17 s depending on the machine; the first call can take longer while the model
   loads.
4. Review the form, and change something (for example the urgency, or a line in *Required
   actions*).
   - The field gets an **EDITED** tag, and the footer lists your corrections.
   - **Task due date** is pre-filled only from a *Deadline* date. You decide the final due date.
5. Click **Approve & create task…**. The dialog shows exactly the payload the server will send.
   Click **Confirm & create task**.
6. The request shows **CRM task TCK-5001 created**, with *your* urgency and a **Human-approved**
   tag.
7. Open **Mock CRM** to see the task, then **Audit log** to see the full trail.

**Failure path:**
1. In **Mock CRM**, tick *Simulate CRM outage*.
2. Approve another request. It lands in **Action failed** with HTTP 503.
3. Untick the outage, then click **Retry CRM action**. The task is created exactly once.

**Reset:** *Reset demo data* reloads the 18 sample requests.

The full manual test script is in [docs/MANUAL_TESTS.md](docs/MANUAL_TESTS.md).

### Tests

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

This runs backend `pytest`, frontend `vitest`, and the TypeScript type-check plus production
build. The covered cases include:
- **Model output:** invalid model output (non-JSON, wrong enums, impossible dates, missing keys)
  with repair retry, and Ollama unreachable.
- **Approval gate:** strict confirmation, double approval, and a preview that must equal the
  submission.
- **Human authority:** human-approved classification wins.
- **State machine:** the code is checked against AGENTS.md.
- **CRM failures:** outage and retry without duplicates, malformed replies, and a timeout after
  the CRM already created the task.
- **Recovery and concurrency:** crash recovery, and a deterministic reset-versus-extraction race.
- **UI:** dialog focus trap and Escape key, polling, readable errors.

To try the **real** model on all samples (this does not touch the app database):

```powershell
cd backend; .\.venv\Scripts\python.exe scripts\try_extraction.py
```

### Reproduce the recorded demonstration

With Ollama running and Playwright's Chromium installed (`cd frontend; npx playwright install chromium`),
record the demonstration:

```powershell
cd frontend; npm run demo
```

Then check the exported video:

```powershell
cd frontend; npm run demo:media-check
```

**What `npm run demo` does:**
1. Starts its own server on a free loopback port with a **new** database under the ignored
   `artifacts/` folder.
2. Records the walkthrough with genuine inference.
3. Publishes the video, screenshots and evidence to `docs/media/`, only if every assertion passes.

Your running app and `backend/data/` are never touched. See [docs/DEMO.md](docs/DEMO.md) for
details.

The **narration** is rebuilt separately from the silent recording, using an isolated environment
and locally supplied model files. See [tools/narration/README.md](tools/narration/README.md).

## Configuration

Copy `.env.example` to `backend/.env` to override the defaults. No secrets are required.

| Variable | Default | Purpose |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server |
| `OLLAMA_MODEL` | `qwen2.5:7b-instruct` | Model used for extraction |
| `OLLAMA_TIMEOUT_SECONDS` | `180` | Per-call timeout |
| `WP_DB_PATH` | `data/workflowpilot.db` | SQLite file (relative to `backend/`) |
| `CRM_BASE_URL` | *(empty)* | Empty means the in-process mock CRM; otherwise a URL implementing the same API |
| `CRM_TIMEOUT_SECONDS` | `10` | CRM call timeout |

## API overview

| Method & path | Purpose |
|---|---|
| `GET /api/requests` | List requests with status (and urgency/type once extracted) |
| `GET /api/requests/{id}` | Full request plus the latest extraction, review and action |
| `POST /api/requests/{id}/extract` | Run real AI extraction and validation |
| `POST /api/requests/{id}/preview-task` | `{data}` → the exact CRM payload approval would send (no side effects) |
| `POST /api/requests/{id}/approve` | `{data, note, confirm: true}` → re-validate, then create the CRM task |
| `POST /api/requests/{id}/reject` | `{reason}` |
| `POST /api/requests/{id}/retry-action` | Retry a failed CRM call with the same idempotency key |
| `GET /api/audit?request_id=` | Audit events, newest first |
| `GET /api/health` | AI and CRM status, with real-vs-simulated labels |
| `POST /api/demo/reset` | Reload the sample data |
| `POST/GET /mock-crm/api/v1/tasks` | **Simulated** CRM API (see `/mock-crm/docs`) |

## Project layout

```
backend/    FastAPI app (app/), mock CRM sub-app (app/mock_crm/), pytest suite (tests/),
            scripts/ (real-model check, isolated demo server)
frontend/   React + Vite + TypeScript dashboard (src/), vitest suite,
            scripts/ (Playwright demonstration and media verification)
docs/       ARCHITECTURE, FEATURE_PLAN, STATUS, DEMO, MANUAL_TESTS, PORTFOLIO, PUBLICATION,
            audits/ (independent reviews, unchanged), media/ (video, captions, screenshots, evidence),
            index.html + showcase.css (static GitHub Pages showcase, not yet published)
tools/      narration/ (reproducible narration pipeline; media tooling only)
scripts/    setup.ps1, start.ps1, test.ps1, showcase.py (stage/preview the static showcase)
AGENTS.md   project rules and acceptance criteria for contributors and AI agents
```

## Limitations

This is the honest scope; [docs/STATUS.md](docs/STATUS.md) has the details.

- **Local, single-user demo.** There is no authentication: every endpoint, including reset and
  the mock CRM's outage switch, is unauthenticated. Keep it on localhost; it is not built for
  public hosting. The GitHub Pages showcase serves only static files and the recorded video, never
  the application.
- **Simulated CRM and fictional intake.** There is no real SaaS integration, email connector or
  webhook endpoint. With a non-default `CRM_BASE_URL`, the UI still shows the bundled mock.
- **Model quality.** `qwen2.5:7b-instruct` is good but imperfect, and its confidence score is
  uncalibrated; human review is the control. There is no measured accuracy evaluation yet.
- **Single process, SQLite.** Recovery of interrupted work runs at startup. The mock CRM is not
  safe under truly concurrent writes.
- **Not production-ready:** backend dependencies are not pinned, and CI covers the unit and
  component tests only. The browser demonstration needs a local Ollama, so it runs locally.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) · [Status and limitations](docs/STATUS.md) ·
  [Feature plan and acceptance criteria](docs/FEATURE_PLAN.md) · [Manual tests](docs/MANUAL_TESTS.md)
- [Demonstration](docs/DEMO.md) · [Narration and verification](docs/media/NARRATION.md) ·
  [Storyboard](docs/media/STORYBOARD.md) · [Recording evidence](docs/media/evidence.json) ·
  [Narration evidence](docs/media/narration-evidence.json)
- [Independent audits](docs/audits/) · [Portfolio summary](docs/PORTFOLIO.md) ·
  [Release, privacy and licensing notes](docs/PUBLICATION.md)

## Licence

**No licence is granted.** This repository is public so that the code can be read and evaluated as
a portfolio project. Public visibility does not give anyone the right to copy, modify or
redistribute it; all rights are reserved. Third-party components keep their own licences. See
[docs/PUBLICATION.md](docs/PUBLICATION.md) for those, and for how this public release was
prepared.
