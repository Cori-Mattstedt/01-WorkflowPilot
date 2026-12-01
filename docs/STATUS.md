# WorkflowPilot — Status, incomplete features, known limitations

_Last updated: 2026-12-01 (M1.5 hardening, the final repairs R1/R2 from the
post-fix audit `docs/audits/POST_FIX_AUDIT.md`, and the portfolio demonstration package)._

## Verified working

### Automated checks (2026-12-01, `scripts\test.ps1`)

- 112 backend tests passed
- 36 frontend tests passed
- TypeScript type-check and production build passed

### Post-fix audit repairs (2026-12-01)

Both defects were reproduced by new tests against the previous code, then fixed. Live checks ran
on an isolated scratch database; the owner demo database hash was identical before and after.

- **R1 — confirmation now submits exactly what the preview showed.**
  - The review form takes a deep-frozen snapshot of the data when *Approve* is clicked. The
    server builds the preview from that snapshot, and *Confirm* submits that same snapshot,
    never the live form.
  - If the form is edited while the preview request is pending, the late preview is discarded
    with a notice; no dialog opens.
  - Tests: three cases in `frontend/src/components/ReviewForm.test.tsx`. The edit-while-pending
    case fails on the previous code.
  - Live check: the preview response was held for 4 s with an in-page fetch delay and the
    Summary was edited meanwhile. The stale preview was discarded and nothing was submitted.
    The second preview's title and description equalled both the submitted data and the payload
    the server stored.
- **R2 — reset can no longer erase work that starts during it.**
  - `reset_demo()` now takes SQLite's write lock (`BEGIN IMMEDIATE`) before its busy check, so
    the check, deletes and reseed are one atomic transaction.
  - Every workflow claim is a write, so it either commits first (reset → 409) or waits for the
    reset and runs on the fresh data.
  - Tests: three cases in `backend/tests/test_reset_race.py`. They pause reset between its check
    and its first DELETE and start a real extraction at that moment. Two fail on the previous
    code (the request was wiped back to `new`); all pass now, consistently across repeated runs.
  - Live check: 60 truly concurrent reset + extract pairs over HTTP. 58 gave reset 409, and 2
    ran the reset first with the extraction then running on fresh data. There were 0 erasures
    and 0 discarded results.
  - Interrupted-operation recovery is unchanged; its tests all pass.

### Clicked through the running app with real Ollama (`qwen2.5:7b-instruct`, 2026-11-30)

M1 vertical slice:
- 18 fictional sample requests seeded and listed.
- Real local AI extraction (2–6 s per request).
- Offline run of all 18 samples (`scripts/try_extraction.py`) after the M1.5 prompt change:
  18/18 schema-valid, all on the first attempt.
- Human review form with edit markers, then explicit confirmation, then exactly one mock CRM
  task.
- Simulated outage → `action_failed` → retry → completed without a duplicate.
- Rejection, and the audit log.

M1.5 hardening:
- **Classification.** Correcting urgency (High → Medium) on REQ-1002 changes the detail header,
  the inbox row and the CRM task priority, with a *Human-approved* tag. Before approval the header
  shows an *AI suggestion* tag.
- **Due dates.**
  - REQ-1002: due date pre-filled with the deadline 9 Dec, not the January start date.
  - REQ-1004: its only date ("duplicate charge date") is classified `other`, so there is no due
    date.
  - REQ-1016: due date 2 Dec, carried into the CRM task.
- **Validation, against the live API.**
  - `confirm` as `"true"` or `1` → 422; a missing `confirm` → 400.
  - A whitespace-only summary, the date `2026-02-31` and unknown fields → 422.
  - The request stays in `needs_review` and no CRM task is created.
- **Retry.** Under a simulated outage: approve → `action_failed` → retry (still failing) →
  `action_failed` → retry → `completed`. Exactly one task; a further retry → 409.
- **Recovery.**
  - The backend was killed during a real extraction of REQ-1005, which stayed in `extracting`.
    After restart it was `extraction_failed` with "Interrupted…", and the re-run succeeded.
  - For REQ-1016 the "CRM created the task but the result was not recorded" state was written to
    the database directly (an in-process CRM call cannot be interrupted by hand). After restart
    it was `action_failed`, and the retry returned the same TCK-5002: no duplicate.
- **Reset guard.** Reset during a running extraction → 409, with the request id named.
  Check-and-delete is atomic since R2 (see above).
- **Polling.** A request opened while an extraction ran elsewhere showed "Extraction in
  progress…" (disabled), then switched to the review form by itself.
- **Narrow screens (~580 px).** Top navigation with Inbox / Audit log / Mock CRM and the status
  lights; the inbox shows the list or the request, with "← Back to inbox".
- **Confirmation dialog.**
  - Shows the server-built payload, including the description with missing details and the due
    date. Since R1 it is bound to the exact snapshot that is submitted.
  - Focus starts on Cancel, Tab wraps inside the dialog, and Escape closes it and returns focus
    to *Approve & create task…*.

### Portfolio demonstration (2026-12-01)

`cd frontend; npm run demo` recorded the published `docs/media/demo.webm`, and
`npm run demo:media-check` verified it. Details: [DEMO.md](DEMO.md).

- **The run.** Real browser run (Playwright Chromium) against a new isolated database on its own
  loopback port, with genuine local inference by `qwen2.5:7b-instruct`: 5.0 s, schema-valid on the
  first attempt, raw output stored.
- **Seven checkpoints all passed:**
  1. fresh inbox;
  2. simulated outage;
  3. live extraction;
  4. approval during the outage, where the preview equals the submitted payload;
  5. safe retry, giving exactly one task;
  6. audit events, including `confirmed: true`;
  7. the task in the mock CRM.
- **Recording.** 103.8 s, 1280×800, VP9, 4.3 MiB. It decodes, seeks and plays in Chromium.
- **Pointer and clicks.** The pointer is visible in 7/7 sampled frames of the exported video, and
  the click marker for 16/16 clicks.
- **Isolation.** The owner database SHA-256 was identical before and after, and no browser
  exceptions occurred.
- **Privacy.** At all seven screenshot moments the screen showed only fictional `.example`/`.test`
  addresses and no local user identifiers.

**Narrated cut (2026-12-01).** `demo-narrated.mp4` is H.264 + AAC. A subtitled version and
SRT/VTT captions are included. It adds a synthetic voice to the unchanged recording: local Kokoro
TTS (`af_heart`, speed 1.08), the same narrator as the LaunchPad portfolio video. Details are in
[NARRATION.md](media/NARRATION.md) and the results in `media/narration-evidence.json`.

- **Source:** `demo.webm` is unchanged.
- **Picture:** SSIM 0.998 against the original.
- **Pointer and clicks:** the click markers are visible for 16/16 clicks, and the pointer regions
  match the original.
- **Sound:** −16.05 LUFS and −1.44 dBTP, 0 clipped samples.
- **Sync:** every line falls inside the window of its on-screen action.
- **Intelligibility:** a local Whisper transcription of the soundtrack has a 0.9% word error rate.
- **Captions:** they match the speech word for word.
- **Playback:**
  - both MP4s play and seek, and the captions load, in a Chromium browser;
  - the static showcase was checked at a 375 px mobile width and at desktop width.
- **Reproducibility:** the pipeline is tracked in `tools/narration/`. Model files are supplied
  locally and are not in git.

### Verified by automated tests only (not exercised live)

- **Ollama unreachable / model missing** → `extraction_failed` with a clear message. Not run live,
  to avoid stopping the local Ollama service.
- **Malformed CRM responses.** JSON-array or HTML error bodies, HTTP 202/204, non-JSON or
  non-object success bodies, numeric/blank/missing task ids, and a crashing client. The bundled
  mock CRM cannot produce these.
- **Timeout after the CRM already created the task** → retry returns the same task.
- **Concurrent retry** → 409; an extraction result arriving after a reset is discarded.
- **Interrupted retry** (process dies while a retry is in flight) → recovered on restart.
- **Server-side preview rejection** shown in the review form. In the UI, client-side checks catch
  the same cases first.

## Incomplete features (planned)

| Feature | Milestone |
|---|---|
| Incoming webhook endpoint (`event_id` dedupe, optional HMAC signature) | M2 |
| "Send test webhook" demo button, webhook source badge | M2 |
| CRM customer records (find-or-create by email); only tasks exist today | M3 |
| Audit log filtering by actor/event type and pagination (free-text filter exists; UI loads newest 500) | M3 |
| Inbox search and urgency filter (status filter chips exist) | M3 |
| Manual data entry when AI extraction fails (today: retry or reject only) | M3 |
| Optional `AI_MODE=simulated` for reviewers without Ollama | M4 |
| Rendered architecture image (Mermaid source exists); narration by a human voice (the narrated cut uses synthetic TTS) | M5 |
| Extraction accuracy evaluation against labelled expectations | M5 |
| License, pinned backend dependency versions (CI runs pytest, vitest and the build on GitHub Actions) | M5 |
| Browser end-to-end tests in CI (the Playwright demo, `npm run demo:check`, needs a local Ollama, so it runs locally only) | M5 |

## Known limitations

- **Model quality.** `qwen2.5:7b-instruct` is good but not perfect, and confidence is the model's
  self-report, **not calibrated**. Human review is the control for this. Observed examples:
  - It can report "nothing missing" when an order number is absent (REQ-1009).
  - It can give high confidence to vague messages (REQ-1007).
  - Date `kind` and `label` are sometimes off: a customer's own meeting may be tagged
    `appointment`, and labels may be terse ("deadline", "start_date").
  - Output varies a little between runs (REQ-1001 urgency was *critical* in one run and *high* in
    another).
- **Recovery runs at startup only.** It is correct because the app is a single process, so
  nothing can still be running at startup. Running two backend processes on one database is not
  supported. While the backend is up, work is bounded by the Ollama timeout (180 s) and the CRM
  timeout (10 s), so nothing stays "in progress" longer than that.
- **Interrupted CRM calls are reported as failures**, even when the CRM may have created the task.
  The retry resolves this safely through the idempotency key. There is no automatic
  reconciliation.
- **Re-run discards corrections.** "Re-run AI" replaces the form with the new suggestion.
- **Single user, no authentication** (by design for a local demo; the audit actor is "user").
  All mutation endpoints, including reset and the mock CRM's outage toggle, are unauthenticated.
  Keep the app on localhost; it is not safe to expose to a network as is.
- **Audit history is append-only during normal operation, but reset deletes it.** Direct calls to
  the mock CRM API (creating tasks, toggling the outage) are not written to the workflow audit
  log.
- **Mock CRM** uses `COUNT(*)`-based task ids and a lookup-then-insert idempotency check. That is
  fine for this single-user demo but not safe under truly concurrent writes. Its outage flag is
  in memory and resets on restart.
- **`CRM_BASE_URL` (non-default) is only partly supported in the UI.** The backend calls the
  configured URL, but the sidebar label, the *Mock CRM* page and the outage toggle still point at
  the bundled mock. `/api/health` does not probe the remote CRM.
- **SQLite, single process.** Fine for a local demo; not intended for concurrent multi-user use.
- **Dates/times** are stored as ISO strings. Sample timestamps use a fixed −05:00 offset and are
  shown in the browser's local time zone.
- **Windows-first scripts.** `scripts/*.ps1` are PowerShell; on macOS/Linux use the manual
  commands in the README.
- **Ports.** The backend defaults to **8089** and the frontend to **5189**, chosen to avoid the
  common 8000/5173, which may already be in use.
- **Node.js 20.19+ or 22.12+** is required by the locked Vite version.
