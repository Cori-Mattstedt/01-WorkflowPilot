# WorkflowPilot — Feature plan and acceptance criteria

Work proceeds in small milestones. A milestone is only "done" when its acceptance criteria are
verified (automated tests where possible, plus a manual check in the running app) and
`docs/STATUS.md` is updated.

Legend: ✅ done and verified · 🟡 partially done · ⬜ not started

---

## M1 — Vertical slice ✅ (verified 2026-11-30)

**Goal:** one complete path works end to end:
sample request → AI extraction → human review → approved mock API action → audit log.

Scope:
- Project skeleton, AGENTS.md, architecture + plan docs.
- 18 fictional 19-AI-89 sample requests seeded into SQLite on first start.
- `POST /api/requests/{id}/extract` calls Ollama (`/api/chat`, JSON-schema constrained output),
  validates the result with Pydantic, retries once with the validation errors, then fails safely.
- Review form: every extracted field is editable; approve requires an explicit confirmation step;
  reject requires a reason.
- Approval validates the human-corrected data with a stricter schema, then calls the mock CRM
  `POST /mock-crm/api/v1/tasks` through an HTTP client with an `Idempotency-Key`.
- Failed CRM calls → `action_failed` + audit event + "Retry" (no duplicates).
- Audit log view and mock CRM records view.
- Dashboard shell with demo-mode banner and live Ollama status.

Acceptance criteria:
- [x] AC1.1 Dashboard lists 18 sample requests with sender, subject, received time, status.
- [x] AC1.2 Selecting a request shows the full original message.
- [x] AC1.3 "Run AI extraction" produces customer, company, email, request type, urgency,
      summary, key dates, required actions, missing details, confidence — from a real Ollama model.
- [x] AC1.4 Non-JSON or schema-invalid model output is retried once and then recorded as
      `extraction_failed` with the errors visible; nothing is sent to the CRM.
- [x] AC1.5 Ollama unreachable → clear error, request returns to a retryable state. _(automated tests only)_
- [x] AC1.6 Reviewer can edit fields; changed fields are recorded as human corrections.
- [x] AC1.7 Approve shows a confirmation describing exactly what will be created (a server-built
      preview since M1.5); the API refuses approval without `confirm: true`.
- [x] AC1.8 Approval with missing required fields (customer name, summary) is refused with 422.
- [x] AC1.9 Approval creates exactly one CRM task; its id is shown in the UI and CRM view.
- [x] AC1.10 CRM failure → `action_failed`; retry succeeds without creating a duplicate.
- [x] AC1.11 Double approval is refused (409).
- [x] AC1.12 Reject records the reason; no CRM call is made.
- [x] AC1.13 Audit log shows every step with time, actor, event type, summary, details.
- [x] AC1.14 Backend and frontend automated tests pass.

## M1.5 — Hardening after independent audit ✅ (verified 2026-11-30)

- Source: `docs/audits/2026-11-30_WorkflowPilot_Codex_PreFix_Audit.md`
- Manual script: `docs/MANUAL_TESTS.md`
- Regression tests: `backend/tests/test_hardening.py`, `backend/tests/test_reliability.py` and
  the frontend `*.test.tsx` files

Priority 1 — correctness:
- [x] AC1.15 After approval, the API, inbox, detail header and CRM task show the human-approved
      urgency/type (`classification_source` = `human`). The AI value is shown only before
      approval, labelled as an AI suggestion.
- [x] AC1.16 The CRM due date is exactly the due date the reviewer chose, or none. It is
      pre-filled only from a date the AI classified as a `deadline`. Other dates never become due
      dates.
- [x] AC1.17 Validation refuses impossible calendar dates, missing schema keys, whitespace-only
      required text, unknown API fields, and any `confirm` value other than JSON `true`.
- [x] AC1.18 Code transitions equal the AGENTS.md state machine, enforced by a test. Retry runs
      as `action_failed → completed | action_failed`.
- [x] AC1.19 Unexpected CRM responses end in `action_failed` with a readable error. Covered:
      non-2xx bodies of any shape, 202/204, non-JSON or non-object bodies, a missing or invalid
      id, and client exceptions.

Priority 2 — reliability:
- [x] AC1.20 After a crash/restart, requests left in `extracting` or with a pending CRM action
      are recovered to a retryable failed state, with an audit event. Retry creates no duplicate.
- [x] AC1.21 Reset is refused while work is in progress, and reset failures are shown in the UI.
- [x] AC1.22 A page opened while work runs on the server polls until it settles.
- [x] AC1.23 Below 1000 px the navigation and system status stay available as a top bar. The
      inbox shows the list or the open request, with a "Back to inbox" control.
- [x] AC1.24 The confirmation dialog shows the server-built payload, including description and
      due date. Focus starts on Cancel, Tab stays inside, Escape cancels, and focus returns to
      the opener.
- [x] AC1.25 Validation errors name the field in plain words, e.g. "Task due date: … is not a
      real calendar date".
- [x] AC1.26 The approval audit event records `confirmed: true`, the idempotency key and the
      payload.

Final repairs from the post-fix audit (`docs/audits/POST_FIX_AUDIT.md`), verified 2026-12-01:
- [x] AC1.27 (R1) *Confirm* submits exactly the immutable snapshot the displayed preview was
      built from. A preview that was pending while the form changed is discarded, never shown.
- [x] AC1.28 (R2) Reset's busy check and its deletions are one atomic write transaction.
      Concurrently started work is either reported (409) or runs after the reset, never erased.

## M2 — Webhook intake & duplicate protection ⬜

- `POST /api/webhooks/inbound-request` accepting a documented JSON payload with `event_id`.
- Optional HMAC signature check with a secret from `WEBHOOK_SECRET` (env).
- Duplicate `event_id` → `200 {"duplicate": true}`, no new request, audit event recorded.
- Malformed payloads → 422 with a helpful message, audit event recorded.
- UI: "Send test webhook" demo button + a "source: webhook" badge.

Acceptance criteria:
- AC2.1 New webhook creates a request visible in the inbox within one refresh.
- AC2.2 Replaying the same `event_id` never creates a second request.
- AC2.3 Bad signature (when secret configured) → 401, audited.
- AC2.4 Tests cover success, duplicate, malformed, bad signature.

## M3 — Robustness & demo controls 🟡 (outage toggle + reset button already done)

- Demo toggle "Simulate CRM outage" in the UI (backend endpoint already exists).
- "Reset demo data" button (backend endpoint already exists).
- Customer records: approval can find-or-create a CRM customer by email in addition to the task.
- Audit log filters (by request, actor, event type) and pagination.
- Inbox filters (status, urgency) and search.

## M4 — Optional simulated-AI mode ⬜

- `AI_MODE=simulated` deterministic extractor so reviewers without Ollama can click through.
  Every simulated extraction must be labelled "Simulated — not AI" in the UI and audit log.

## M5 — Portfolio packaging 🟡 (demonstration package done 2026-12-01)

- [x] Genuine screenshots, a continuous recorded demonstration with a visible pointer, a narration
      script and a storyboard in `docs/media/`, made by a reproducible, assertion-backed Playwright
      run (`frontend/scripts/demo.mjs`, documented in `docs/DEMO.md`).
- [x] Narrated portfolio cut `docs/media/demo-narrated.mp4` (synthetic voice, H.264/AAC), a
      subtitled version and SRT/VTT captions; the silent `demo.webm` is kept unchanged.
- [x] The recording is verified in a browser (length, seeking, playback, pointer and click markers
      visible in the exported file) by `npm run demo:media-check`.
- Architecture diagram image.
- Model comparison notes (e.g., qwen2.5:7b vs llama3.1:8b) with measured accuracy on the
  sample set (a small evaluation script with expected labels).
- [x] GitHub Actions CI running pytest + vitest + build (`.github/workflows/ci.yml`).
