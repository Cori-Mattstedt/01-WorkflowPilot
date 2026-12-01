# WorkflowPilot — demonstration storyboard

Scene-by-scene plan of the recorded run in [`demo.webm`](demo.webm) (103.8 s, run
`2026-12-01T14-07-48-241Z-565be6d4`). Every scene is driven through the real UI by
[`frontend/scripts/demo.mjs`](../../frontend/scripts/demo.mjs); the **Verified** column lists what the
script asserts against the application's own API before it continues. A failed assertion stops the
run and nothing is published.

| # | Video time | Scene | Pointer / on-screen action | Caption mode | Verified | Screenshot |
|---|---|---|---|---|---|---|
| 0 | 0.0–3.2 s | Title card | — | chapter card | — | — |
| 1 | 3–9.5 s | Inbox overview | Points at the demo-mode banner, then the *Local AI — REAL* / *Mock CRM — SIM* status lights | WORKFLOWPILOT | Fresh isolated DB: 18 requests, all `new`; app sees Ollama and the model; CRM is the simulated mock | [`01-inbox.png`](01-inbox.png) |
| 2 | 9.5–17 s | Prepare a controlled failure | Clicks *Mock CRM*, points at the simulation notice, ticks *Simulate CRM outage* | SIMULATED CRM | `/api/health` reports `crm.outage = true` | — |
| 3 | 17–24 s | Open a fictional request | Clicks *Inbox*, opens REQ-1002 (25 laptops), rests on the original message | USER ACTION | Message body shown | — |
| 4 | 24–30 s | **Live local inference** | Clicks *Run AI extraction*; amber frame + “waiting for local Ollama · live, not pre-recorded” banner while the button counts seconds | LIVE AI INFERENCE | Request `needs_review`; extraction valid; engine `ollama:qwen2.5:7b-instruct`; raw model output stored; created during this run; `extraction.succeeded` audited (actor `ai`) | — |
| 5 | 30–45 s | Review the suggestion | Points at the *AI suggestion* header, confidence meter, key dates with their kinds, *Task due date* (deadline-only suggestion), *Missing details* | VERIFIED RESULT | — (assertions in scene 4) | [`02-ai-extraction.png`](02-ai-extraction.png) |
| 6 | 45–60 s | Human correction | Sets urgency to *Medium* (if the AI chose otherwise), types an extra required action; *EDITED* tags and “You changed: …” appear | USER ACTION | An *edited* marker is visible | — |
| 7 | 60–68 s | Server-built approval preview | Clicks *Approve & create task…*; points at the description and the added checklist item | USER ACTION (beside dialog) | `POST /preview-task` 200; dialog shows *Medium* and the added action | [`03-approval-preview.png`](03-approval-preview.png) |
| 8 | 68–73 s | Confirm during the outage | Clicks *Confirm & create task*; *CRM action failed* with HTTP 503 | SIMULATED CRM | Status `action_failed`; error contains 503; **submitted payload equals the preview**; 0 CRM tasks | [`04-crm-outage.png`](04-crm-outage.png) |
| 9 | 73–76 s | Restore the CRM | Clicks *Mock CRM*, unticks the outage | SIMULATED CRM | Checkbox unticked | — |
| 10 | 76–85 s | Safe retry | Clicks *Inbox*, *Retry CRM action*; *CRM task TCK-5001 created*; header shows *Human-approved* | USER ACTION → VERIFIED RESULT | Status `completed`; exactly 1 CRM task; same idempotency key; payload equals preview; `classification_source = human`; urgency `medium` | [`05-completed.png`](05-completed.png) |
| 11 | 85–94 s | Audit trail | Clicks *Audit log*, types `REQ-1002` into the filter, expands `review.approved` | USER ACTION → VERIFIED RESULT | Audit contains `extraction.started`, `extraction.succeeded`, `review.approved`, `crm.call_failed`, `action.retry_requested`, `crm.task_created`; approval actor `user`, `confirmed: true`, approved payload equals preview | [`06-audit-approval.png`](06-audit-approval.png) |
| 12 | 94–100 s | Task in the simulated CRM | Clicks *Mock CRM*, rests on task TCK-5001 (Medium, due 9 Dec 2026, added checklist item) | VERIFIED RESULT | Task card visible with the added action; no personal data on screen | [`07-crm-task.png`](07-crm-task.png) |
| 13 | 100–103.8 s | Closing card | — | chapter card | Owner database SHA-256 unchanged; no browser exceptions | — |

## Visual language

- **Pointer:** Playwright's built-in screencast pointer, animated from each action point to the
  next (`page.screencast.showActions`). It is drawn by Playwright, not by the application.
- **Click marker:** a magenta ring (46 px) at the exact click point; target elements get a brief
  magenta outline.
- **Captions:** a dark lower-third with a coloured mode chip. While the confirmation dialog is open
  the caption moves beside the dialog so it never covers the *Confirm* button.
- **AI waiting:** an amber frame around the whole screen plus a pill banner — visibly different from
  any user action, and the pointer stays still.
- **Screenshots** are taken with every decoration hidden, so they show only the application.
