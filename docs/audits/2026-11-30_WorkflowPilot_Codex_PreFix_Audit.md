**Readiness verdict: NOT READY for an independently verified public demonstration.** This is a substantial local demo implementation, with a coherent architecture and meaningful tests. However, launch verification remains outstanding, several correctness defects need repair, and the full product acceptance criteria are incomplete.

This audit was read-only. I inspected the tracked source, configuration, documentation, tests, dependency metadata, existing build/test artifacts, and SQLite data. I also performed read-only service checks and small validation checks in memory. I did **not** install packages, launch the application, execute the test suites/build, edit application files, modify Git, or deploy anything.

**A. What is fully implemented**

These features have complete source implementations; that does not establish a fresh runtime pass.

| Feature | Evidence and qualification |
|---|---|
| Fictional request inbox | Eighteen sample requests, original message display, status filters, request selection. The existing database contains all eighteen. |
| Local AI extraction | An actual Ollama `/api/chat` client, structured-output schema, deterministic temperature setting, prompt construction, and response parsing. |
| Validation and repair | Pydantic validation, one repair retry for invalid output, and a terminal extraction failure path. Validation has gaps described below. |
| Human review | Editable business fields, correction indicators, reviewer notes, and rejection. |
| Approval gate | UI confirmation dialog and a backend check requiring a truthy `confirm` value before workflow task creation. |
| Mock CRM workflow | Task creation, task listing, simulated outage, action failure reporting, retry, and sequential idempotent replay. |
| Persistence | SQLite tables for requests, extractions, reviews, actions, audit events, and mock CRM tasks. |
| Audit interface | Global audit table, expandable event details, text filtering, and per-request history. |
| Demo controls | Reset and simulated CRM outage controls. |
| API documentation | FastAPI OpenAPI documentation for the main application and mounted mock CRM. |

The separation between routers, workflow logic, extraction, transport clients, schemas, and persistence is understandable and appropriate for this project’s size. Dependency injection makes the core workflow testable without Ollama.

**B. What is partially implemented or simulated**

- **CRM is simulated.** The default client uses `httpx.ASGITransport` against a mounted FastAPI application. It exercises HTTP request/response semantics without crossing a network boundary. This is useful integration practice, but it is not evidence of integration with a SaaS vendor.
- **Email and web-form requests are fixtures.** There is no email account connection or working inbound form integration.
- **Webhook intake is absent.** There is no inbound endpoint, event-ID deduplication, signature verification, or webhook test suite. Product acceptance criterion 8 is unmet.
- **Customer synchronization is absent.** Only mock CRM tasks exist; there is no customer lookup or find-or-create workflow.
- **Audit retrieval is limited.** The UI loads the default newest 500 events and filters that subset. There is no pagination or complete historical search.
- **No AI-free demonstration mode exists.** A reviewer needs Ollama and the model for the central workflow.
- **No measured extraction accuracy evaluation exists.** The sample runner checks schema validity, without expected answers or accuracy scoring.
- **Portfolio packaging is unfinished:** no tracked screenshots, demo recording, CI workflow, or project license.

These omissions are generally disclosed in [STATUS.md](C:/AI-Portfolio/01-WorkflowPilot/docs/STATUS.md). The project should be presented as an implemented M1 vertical slice.

The technology stack is:

| Layer | Stack |
|---|---|
| Frontend runtime | React, React DOM, TypeScript, browser Fetch API, handwritten CSS |
| Frontend tooling | Vite, React Vite plugin, TypeScript compiler |
| Frontend testing | Vitest, jsdom, Testing Library, user-event, jest-dom |
| Backend | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, HTTPX |
| Persistence | Standard-library `sqlite3`; no ORM |
| Backend testing | pytest, FastAPI/Starlette TestClient, fake LLM |
| AI service | Ollama; default model `qwen2.5:7b-instruct` |
| Local orchestration | PowerShell scripts |

Installed backend versions include FastAPI **0.165.0**, Uvicorn **0.55.0**, HTTPX **0.29.0**, Pydantic **2.14.4**, and pytest **9.2.0**. The frontend lockfile records React **19.3.1**, Vite **7.3.8**, TypeScript **5.8.3**, and Vitest **3.2.7**, with 211 package entries.

No authentication provider, cloud service, real CRM SDK, vector database, or hosted AI API is implemented.

**C. What is broken or unverified**

1. **Human corrections do not become the displayed classification.**  
   The request list and detail derive urgency/type from AI extraction data, even after approval stores corrected values. Changing “critical” to “high” creates a high-priority task while the request can still display “critical.” This undermines the review workflow’s clarity. See [workflow.py](C:/AI-Portfolio/01-WorkflowPilot/backend/app/services/workflow.py:127).

2. **Task due dates are inferred incorrectly from arbitrary dates.**  
   The payload builder selects the earliest date, regardless of its meaning. An “issue started” date can override the requested completion deadline. An in-memory check with November 30 as issue onset and December 4 as completion selected November 30. Existing tests encode this behavior rather than challenge it. See [workflow.py](C:/AI-Portfolio/01-WorkflowPilot/backend/app/services/workflow.py:71).

3. **Validation is weaker than the documented contract.**  
   In-memory checks confirmed acceptance of:
   
   - Impossible calendar date `2026-02-31`.
   - Output omitting customer fields, dates, actions, and missing details.
   - An approved summary containing only three spaces.
   - `"true"` and `1` as confirmation values through boolean coercion.

   Requiring every field in the schema sent to Ollama does not make those fields required in server-side validation. Extra fields are also silently ignored. These are contract weaknesses, rather than evidence that schema validation is absent. See [schemas.py](C:/AI-Portfolio/01-WorkflowPilot/backend/app/schemas.py:51).

4. **Retry violates the mandated state machine.**  
   `retry_action()` changes `action_failed → approved`, a transition expressly excluded by AGENTS.md. The implementation and tests need reconciliation with the project contract. See [workflow.py](C:/AI-Portfolio/01-WorkflowPilot/backend/app/services/workflow.py:301).

5. **Interrupted operations can become permanently stuck.**  
   There is no recovery for requests left in `extracting` or `approved` after interruption. The latter can occur after approval commits but before the CRM result is persisted. The retry endpoint only accepts `action_failed`. Resetting the demo is destructive recovery, not workflow recovery.

6. **Unexpected CRM responses can escape error handling.**  
   On an error response, `resp.json().get(...)` assumes a JSON object. A valid JSON array raises an uncaught `AttributeError`, bypassing the intended `CRMError` handling. Successful responses only check that an `id` key exists, without validating its type or content. These are source-confirmed weaknesses; I did not reproduce them through the running application. See [crm_client.py](C:/AI-Portfolio/01-WorkflowPilot/backend/app/services/crm_client.py:44).

7. **Responsive navigation is incomplete.**  
   At widths below 1000px, CSS hides the entire sidebar without providing replacement navigation. Audit log, Mock CRM, and system indicators become inaccessible through their normal controls. See [styles.css](C:/AI-Portfolio/01-WorkflowPilot/frontend/src/styles.css:295).

8. **Several UI recovery details are missing.**
   
   - Reset failures have no user-facing exception handling.
   - Reloading an in-progress extraction provides no polling to its eventual result.
   - The confirmation modal lacks focus containment.
   - The confirmation preview omits the description containing missing details, despite documentation saying it shows exactly what will be sent.

9. **Non-default CRM configuration is misleading.**  
   With `CRM_BASE_URL` configured, the UI still displays “Mock CRM” and “SIM,” lists the local mock’s tasks, and controls the local mock’s outage flag. The health response does not check the configured remote CRM.

**Launch evidence**

- Ollama responded successfully, and `qwen2.5:7b-instruct` is installed.
- Neither backend port **8089** nor frontend port **5189** was accepting connections.
- The virtual environment, frontend dependencies, and production build artifacts exist.
- SQLite’s read-only quick check returned `ok`, with no foreign-key violations.
- The database contains eighteen `new` requests and no extraction/review/action records, so it supplies no retained end-to-end success evidence.

A fresh launch was not attempted because application startup initializes SQLite. Consequently, **the documented installation/start sequence remains independently unverified**.

There is also a documented prerequisite error: “Node.js 20+” is too broad. The locked Vite and React plugin require **Node 20.19+ or 22.12+** on those release lines.

**Existing test coverage**

| Suite | Cases present | What it covers |
|---|---:|---|
| Backend | 37 | Parsing, schema errors, extraction repair/failure, approval checks, corrections, sequential double approval, CRM outage/retry, rejection, reset, idempotent replay |
| Frontend | 17 | Review form, confirmation/cancellation, selected request-detail flows, preview formatting, API error formatting |

Existing pytest cache lists 37 cases with an empty last-failure record. Vitest’s cached results show all three frontend test files without failures. A built frontend also exists. These are historical artifacts, not a fresh verification run.

There is **no measured line/branch coverage report**. Important missing tests include:

- Actual Ollama client HTTP behavior and malformed service responses.
- Concurrent approval, extraction, CRM creation, and reset.
- CRM timeout after the remote task has already been created.
- Process interruption and restart recovery.
- Corrected classification display and date semantics.
- Calendar-invalid dates and whitespace-only approval data.
- App navigation, reset errors, responsive behavior, and keyboard accessibility.
- Browser end-to-end tests against the real backend.

**D. Security and reliability concerns**

The defaults are suitable for a deliberately local, fictional-data demo. They are unsuitable for unrestricted internet exposure.

- **Unauthenticated mutation endpoints:** anyone who can reach the service can approve, reject, reset all data, toggle outages, or directly create mock tasks.
- **CORS is not authorization or CSRF protection.** The bodyless reset endpoint has no explicit origin protection. Its cross-origin exploitability was not exercised.
- **Confirmation is not explicitly retained in the audit event.** `review.approved` records the review ID, corrections, and note, but omits `confirm: true`, contrary to the project’s explicit audit requirement. The backend confirmation check itself exists. See [workflow.py](C:/AI-Portfolio/01-WorkflowPilot/backend/app/services/workflow.py:267).
- **Audit history is not immutable.** Reset deletes it; direct mock CRM creation and outage changes are not recorded in the workflow audit. “Append-only” needs qualification.
- **Reset is uncoordinated with in-flight operations.** Resetting during extraction or CRM execution can invalidate the operation’s assumptions and records.
- **Mock CRM concurrency is fragile.** Task IDs use `COUNT(*)`, and idempotency uses a separate lookup before insert. Unique constraints prevent duplicate stored keys but do not guarantee graceful concurrent responses.
- **No resource controls:** repeated extraction requests across different samples can consume local model capacity. There is no queue, concurrency limit, or rate limiting.
- **Dependency reproducibility is uneven:** frontend dependencies are locked; backend requirements use open-ended minimum versions without a lock or constraints file.

Positive controls include parameterized SQL, foreign keys, transactional workflow writes, server-side validation, conditional status updates, and idempotency keys.

No obvious embedded credentials or real customer data were found in the tracked source. `.env` and the default database location are ignored. This was not a specialist secret-scanning or vulnerability-scanning exercise, so it does not certify the repository as vulnerability-free.

**E. What you can demonstrate to an employer today**

The strongest honest description is:

> “A local AI-assisted intake prototype using Ollama, schema validation, human review, and an idempotent simulated CRM workflow, with SQLite persistence and automated tests.”

It demonstrates useful applied engineering: separating untrusted model output from approved actions, service boundaries, validation, failure handling, and testability.

After a successful authorized smoke test, the intended demonstration is compelling: extract a request, correct it, confirm task creation, inspect the audit trail, then simulate an outage and retry.

For someone unfamiliar with the project, the README, original-message view, workflow steps, and real/simulated labels make the core concept understandable. Its present usefulness is as a supervised workflow prototype; it cannot ingest actual incoming business requests.

Portfolio suitability:

- **Applied AI roles:** relevant evidence, strengthened substantially by a labeled evaluation.
- **AI implementation roles:** a credible project once correctness issues and launch evidence are addressed.
- **SaaS integration roles:** demonstrates integration patterns, but does not yet demonstrate vendor authentication, webhooks, pagination, rate limits, or a real vendor API.
- **Production engineering claims:** unsupported at present.

**F. Prioritized repairs and improvements**

1. **Before claiming verified demo readiness:** execute the full test/build suite and documented launch, then retain reproducible results.
2. **Repair correctness:** calendar validation, meaningful required fields, explicit due-date selection, and authoritative human-corrected classification.
3. **Repair workflow guarantees:** reconcile retry transitions, record confirmation explicitly, validate CRM responses, recover interrupted operations, and coordinate reset.
4. **Add regression tests** for those defects, including concurrent operations and timeout-after-create recovery.
5. **Improve demonstration usability:** responsive navigation, reset error handling, in-progress refresh, complete action preview, and keyboard-safe dialogs.
6. **Make installation reproducible:** correct Node requirements and constrain backend dependencies.
7. **Prepare GitHub presentation:** choose a license, add screenshots/video, CI, measured evaluation results, and a concise limitations statement. Perform a dedicated secret/history review before publication.
8. **Complete webhook intake** if presenting the full planned product as complete. Otherwise retain its explicit roadmap status.
9. **Choose the demonstration delivery model:** a recorded/local demonstration can remain unauthenticated and loopback-only. An interactive public deployment needs a separately approved isolation/access-control design.

Publishing source on GitHub and operating a public server are different decisions. The former is much closer; the latter needs additional controls.

**G. Exact launch and manual-test commands**

These are for a **separately authorized execution phase**. They were not executed during this audit.

Use Node **22.12+** or a compatible supported version, Python 3.11+, and PowerShell.

```powershell
Set-Location C:\AI-Portfolio\01-WorkflowPilot

# Install dependencies; creates local environment files.
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

# Only needed if the default model is missing.
ollama pull qwen2.5:7b-instruct

# Starts the application and initializes/seeds SQLite.
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

If Ollama is not already running, start it in another terminal:

```powershell
ollama serve
```

Open:

- [Dashboard](http://localhost:5189)
- [Backend API documentation](http://127.0.0.1:8089/docs)
- [Simulated CRM API documentation](http://127.0.0.1:8089/mock-crm/docs)

Read-only smoke checks after launch:

```powershell
Invoke-RestMethod http://127.0.0.1:8089/api/health

$requests = Invoke-RestMethod http://127.0.0.1:8089/api/requests
$requests.Count

Invoke-RestMethod http://127.0.0.1:8089/mock-crm/api/v1/tasks
```

Expected initial request count: **18**.

Manual acceptance sequence:

1. Open REQ-1001; run extraction and compare every field against the message.
2. Change urgency and an action. Cancel approval once; confirm no task exists.
3. Approve explicitly; verify one task, corrected payload, external ID, and audit events.
4. Compare request urgency with task priority—this should expose the current display defect.
5. Enable CRM outage, approve another extracted request, and verify `action_failed`.
6. Disable outage and retry; verify one task and the same idempotency key.
7. Reject another request; verify no task is created.
8. Restart the application and verify persistence.
9. Test keyboard navigation and a viewport below 1000px.
10. Reset only after finishing; it deletes accumulated evidence.

Separately execute the existing verification suite:

```powershell
Set-Location C:\AI-Portfolio\01-WorkflowPilot
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

For real-model schema-validity checks without touching the application database:

```powershell
Set-Location C:\AI-Portfolio\01-WorkflowPilot\backend
.\.venv\Scripts\python.exe scripts\try_extraction.py
```

That last command measures successful parsing/validation, **not extraction accuracy**.

**H. Final readiness assessment**

**NOT READY** for an independently verified recruiter-facing public demonstration.

The implementation is a credible local-demo candidate with substantial engineering substance. A successful fresh launch/test run, targeted correctness repairs, and portfolio evidence would materially change that assessment. The repository does not yet support claims of a complete intake product, production readiness, or real SaaS integration.

Phase 1 is complete. I have stopped without making changes and will await authorization.