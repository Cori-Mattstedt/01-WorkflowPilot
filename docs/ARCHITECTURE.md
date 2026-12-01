# WorkflowPilot — Architecture

## Overview

```mermaid
flowchart LR
    subgraph Browser["React + Vite dashboard (localhost:5189)"]
        INBOX[Inbox & request detail]
        REVIEW[Review form<br/>edit / approve / reject]
        AUDITV[Audit log view]
        CRMV[Mock CRM view]
    end

    subgraph Backend["FastAPI backend (localhost:8089)"]
        API["/api routers<br/>requests · audit · system"]
        WF[workflow service<br/>status machine + approval gate]
        EX[extraction service<br/>prompt · parse · validate · retry]
        CRMC[CRM client<br/>httpx + Idempotency-Key]
        AUD[audit service]
        DB[(SQLite<br/>workflowpilot.db)]
        subgraph MOCK["/mock-crm  (SIMULATED API)"]
            CRMAPI[Mock CRM / ticketing API<br/>POST/GET /api/v1/tasks]
        end
    end

    OLLAMA[(Ollama<br/>localhost:11434<br/>REAL local LLM)]

    INBOX -- fetch /api --> API
    REVIEW -- approve(confirm=true) --> API
    AUDITV --> API
    CRMV -- GET /mock-crm/api/v1/tasks --> CRMAPI
    API --> WF
    WF --> EX
    EX -- POST /api/chat<br/>format = JSON schema --> OLLAMA
    WF --> CRMC
    CRMC -- HTTP (in-process ASGI or real URL) --> CRMAPI
    WF --> AUD
    AUD --> DB
    WF --> DB
    CRMAPI --> DB
```

## Request lifecycle

```mermaid
stateDiagram-v2
    [*] --> new
    new --> extracting: user clicks "Run AI extraction"
    extracting --> needs_review: valid JSON matching schema
    extracting --> extraction_failed: invalid twice / Ollama error / interrupted (startup recovery)
    extraction_failed --> extracting: retry
    needs_review --> extracting: re-run
    needs_review --> rejected: user rejects (reason required)
    needs_review --> approved: user approves (confirm=true, data re-validated)
    approved --> completed: CRM task created
    approved --> action_failed: CRM error / timeout / interrupted (startup recovery)
    action_failed --> completed: retry (same Idempotency-Key)
    action_failed --> action_failed: retry fails again
    new --> rejected
    extraction_failed --> rejected
```

These are the only transitions. They are listed in `TRANSITIONS` in
`backend/app/services/workflow.py`, and `_transition()` raises on anything else.
`tests/test_hardening.py::test_code_state_machine_matches_agents_md` parses AGENTS.md section 4
and fails if code and documentation ever disagree.

A retry does **not** go back through `approved`. The request stays `action_failed` while the
retry runs. The action row is claimed `failed → pending`, so a second concurrent retry gets 409.

## Components

| Component | Real or simulated | Notes |
|---|---|---|
| React dashboard | Real | Vite dev server proxies `/api` and `/mock-crm` to the backend. |
| FastAPI backend | Real | Single process, app factory `create_app()` for testability. |
| SQLite | Real | Standard-library `sqlite3`, file at `backend/data/workflowpilot.db` (git-ignored). |
| Ollama extraction | **Real local AI** | `POST /api/chat` with `format` set to the JSON schema, `temperature 0`. |
| Schema validation | Real | Pydantic v2: `ExtractionResult` (AI output) and `ApprovedTaskData` (stricter, for approval). |
| Mock CRM / ticketing API | **Simulated** | Separate FastAPI sub-app mounted at `/mock-crm`, own OpenAPI docs at `/mock-crm/docs`, own tables (`crm_tasks`). Supports simulated outages. |
| CRM client | Real HTTP client | `httpx.AsyncClient`. By default talks to the mock CRM in-process via `ASGITransport`; set `CRM_BASE_URL` to point it at any HTTP server implementing the same contract. |
| Sample data | **Fictional** | 18 requests to fictional company 19-AI-89; `.example` / `.test` email domains only. |

## Safety design

- **AI output is never trusted.** It is parsed (code fences stripped), validated against
  `ExtractionResult`, retried once with the validation errors fed back, and otherwise recorded as a
  failed extraction with the raw response stored for debugging.
- **Strict schemas.**
  - Every key of the extraction schema must be present. Nullable fields may be `null` and lists
    may be empty.
  - Strings are whitespace-stripped before length checks.
  - Dates must be real calendar dates; `2026-02-31` is refused.
  - Extra keys in *model* output are dropped and never stored or acted on. Extra keys in *API*
    input (approval, preview, rejection) are refused with 422.
- **Approval gate.** `POST /api/requests/{id}/approve`:
  - Requires `confirm` to be the JSON boolean `true`. `"true"` or `1` gives 422; a missing value
    gives 400.
  - Re-validates the human-edited data against `ApprovedTaskData`. Required: customer name, a
    summary of at least 3 characters, request type, urgency, and an explicit `due_date` key.
  - Only `needs_review` requests can be approved (409 otherwise), which blocks double submits.
  - The `review.approved` audit event records `confirmed: true`, the idempotency key and the
    exact approved payload.
- **Preview = what is sent.** `POST /api/requests/{id}/preview-task` validates the reviewed data
  and returns the payload built by `build_task_payload()`, the same function approval uses. It
  has no side effects. The confirmation dialog shows this server-built payload. The review form
  deep-freezes the data it sends for preview, and *Confirm* submits that same snapshot. A preview
  that returns after the form was edited is discarded, so a stale preview can never be confirmed.
- **Human data is authoritative.** Once a request is approved, the API and UI take its
  urgency/type from the approved review (`classification_source: "human"`). Before that they show
  the AI suggestion (`"ai"`). The AI output stays stored for the record.
- **No inferred deadlines.** The model labels each key date `deadline | appointment | other`. The
  review form pre-fills *Task due date* only from the earliest `deadline` date. The CRM task gets
  exactly the due date the reviewer chose, or none. Other dates never become due dates.
- **Idempotent external writes.** The CRM call uses
  `Idempotency-Key: wp-<request_id>-review-<review_id>`. The mock CRM returns the existing task
  for a repeated key. So a retry after a timeout cannot create a duplicate, even when the CRM had
  already created the task.
- **Untrusted CRM responses.** Anything other than HTTP 200/201 with a JSON object carrying a
  non-empty string `id` becomes a controlled `CRMError`. Unexpected exceptions in the call are
  also contained. The request always ends in `completed` or `action_failed`, never stuck in
  `approved`.
- **Failure isolation.** CRM errors/timeouts are caught, recorded in `actions.last_error` and the
  audit log, and the request moves to `action_failed` with a retry button.
- **Recovery of interrupted work.**
  - On startup, `recover_interrupted()` moves `extracting → extraction_failed` and marks pending
    CRM actions `failed` (`approved → action_failed`), with an `*.interrupted` audit event. This
    is safe because the app is a single process, so nothing can still be running at startup.
  - Both states are then retryable through the normal buttons.
  - Demo reset is refused (409) while work is in progress. The check and the deletions run in
    one `BEGIN IMMEDIATE` transaction, so work claimed concurrently either blocks the reset or
    waits for it; it is never erased.
  - An extraction result that arrives after its request left `extracting` is discarded.
- **Audit trail.** Every transition writes an `audit_events` row: timestamp, actor
  (`user`, `ai`, `system`, `crm`), event type, summary, JSON details (including which fields the
  human corrected).

## Data model (SQLite)

| Table | Purpose |
|---|---|
| `requests` | Incoming business requests (sample or webhook) and their workflow status. |
| `extractions` | Every extraction attempt: model, raw output, parsed data, validity, errors, duration. |
| `reviews` | Human decision: approved/rejected, final data, corrected fields, note. |
| `actions` | External actions (CRM task creation): idempotency key, attempts, status, CRM id, error. |
| `audit_events` | Append-only event history. |
| `crm_tasks` | Storage owned by the **mock** CRM sub-app (stand-in for an external system). |
