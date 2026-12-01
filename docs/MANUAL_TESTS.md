# WorkflowPilot — manual test script

Step-by-step checks a person can run against the real app (real Ollama, simulated CRM).
Automated equivalents live in `backend/tests/test_hardening.py` and the frontend vitest suite.

## 0. Start clean

```powershell
Set-Location C:\AI-Portfolio\01-WorkflowPilot
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

Open http://localhost:5189 in a desktop-width browser window and click **Reset demo data**
(top right) so every request starts as **New**.

## Part 1 — Priority 1 correctness fixes

### 1.1 Human corrections become the authoritative classification

1. Open **REQ-1002** (Marcus Oyelaran, "Quote request: 25 laptops"). Click **Run AI extraction**.
2. The header shows the AI's urgency and type with a grey dashed **AI suggestion** tag.
3. Change **Urgency** to a different value (e.g. *Medium* if the AI said *High*). It gets an
   **EDITED** tag.
4. Click **Approve & create task…**, then **Confirm & create task**.
5. Expected:
   - The header shows your urgency with a green **Human-approved** tag.
   - The inbox row for REQ-1002 shows your urgency, not the AI's.
   - **Mock CRM** shows the task with your priority.
   - The **Audit log** still records the AI's original value in `extraction.succeeded`.

### 1.2 Only a reviewer-chosen due date reaches the CRM

1. Open **REQ-1002** again before approving (or another fresh request with several dates, e.g.
   **REQ-1011**). After extraction, look at **Key dates**: each row now has a kind
   (*Deadline / Appointment / Other / reference*).
2. **Task due date** is pre-filled only from a date the AI classified as **Deadline**. The hint
   below it names that date. With no deadline it stays empty ("The AI found no deadline").
3. Open **REQ-1004** (duplicate charge). Any date it extracts is a reference date, so
   **Task due date** must stay empty.
4. On any request, clear **Task due date**, approve, and confirm. The confirmation dialog shows
   *Due date: None*, and the Mock CRM task has no due date.
5. Set **Task due date** to a date of your own. The field gets an **EDITED** tag, and the CRM
   task carries exactly that date.

### 1.3 Stricter validation (API)

With a request in **Needs review** (extract **REQ-1016** first), run in PowerShell:

```powershell
$d = (Invoke-RestMethod http://127.0.0.1:8089/api/requests/REQ-1016).extraction.data
$d | Add-Member -NotePropertyName due_date -NotePropertyValue $null -Force
function Try-Approve($body) {
  try { Invoke-RestMethod -Method Post -ContentType 'application/json' `
          -Uri http://127.0.0.1:8089/api/requests/REQ-1016/approve -Body ($body | ConvertTo-Json -Depth 6) }
  catch { $_.Exception.Response.StatusCode.value__ }
}
Try-Approve @{ data = $d; confirm = "true" }                               # expect 422
Try-Approve @{ data = $d; confirm = 1 }                                    # expect 422
Try-Approve @{ data = $d }                                                 # expect 400
$bad = $d.PSObject.Copy(); $bad.summary = "   ";          Try-Approve @{ data = $bad; confirm = $true }  # 422
$bad = $d.PSObject.Copy(); $bad.due_date = "2026-02-31";  Try-Approve @{ data = $bad; confirm = $true }  # 422
(Invoke-RestMethod http://127.0.0.1:8089/api/requests/REQ-1016).status    # still needs_review
(Invoke-RestMethod http://127.0.0.1:8089/mock-crm/api/v1/tasks).Count     # no new task
```

In the UI: clear **Summary** (or type only spaces) and click **Approve & create task…**. The
dialog must not open, and the field shows "Required".

### 1.4 Retry follows the documented state machine

1. In **Mock CRM**, tick **Simulate CRM outage**.
2. Approve a reviewed request (e.g. **REQ-1016**). It lands in **Action failed** with
   `HTTP 503 (error)`.
3. Click **Retry CRM action** while the outage is still on. It stays **Action failed**, and
   *Attempts* goes up by one.
4. Untick the outage, go back, and click **Retry CRM action**. Status becomes **Completed**.
5. **Mock CRM** lists exactly one task for that request. The request history shows
   `crm.call_failed → action.retry_requested → crm.call_failed → action.retry_requested →
   crm.task_created`, with the same idempotency key throughout. The request never returns to
   *Approved*.

### 1.5 Unexpected CRM responses fail safely

These cannot be triggered from the UI because the mock CRM always answers correctly. They are
covered by `backend/tests/test_hardening.py`:

- error bodies that are JSON arrays, HTML or empty
- HTTP 202/204
- non-JSON or non-object success bodies
- missing, numeric or blank task ids
- a client crash
- a timeout after the CRM already created the task

Run them alone with:

```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest tests\test_hardening.py -q
```

## Part 2 — Priority 2 reliability and usability fixes

### 2.1 Recovery after an interrupted extraction

1. With `scripts\start.ps1` running, open a **New** request (e.g. **REQ-1012**) and click
   **Run AI extraction**.
2. Within 1–2 seconds, before the result appears, press `Ctrl+C` in the terminal running
   `start.ps1`. Both servers stop.
3. Start again with `powershell -ExecutionPolicy Bypass -File scripts\start.ps1` and reload the
   page.
4. Expected:
   - **REQ-1012** is **Extraction failed** with *"Interrupted: the backend stopped before the AI
     result was saved…"*.
   - **Retry extraction** works.
   - The history contains `extraction.interrupted` (actor *system*).

(An interrupted CRM call recovers the same way, to **Action failed** with a safe retry. The
in-process mock CRM answers in milliseconds, so this is covered by
`backend/tests/test_reliability.py` rather than by hand.)

### 2.2 Reset is refused while work is running

1. Click **Run AI extraction** on a **New** request. While it runs, click **Reset demo data**
   and confirm.
2. Expected: a red banner *"Demo reset failed: Cannot reset while work is in progress
   (REQ-…)"*. Nothing is deleted, and the extraction finishes normally.
3. Click **Reset demo data** again after it finishes. The reset works.

### 2.3 A page opened during server work keeps itself up to date

1. Open the dashboard in two browser tabs.
2. In tab A, open a **New** request and click **Run AI extraction**.
3. Immediately open the same request in tab B. It shows **Extracting** and a disabled
   **Extraction in progress…** button.
4. Within about 2 seconds of the model finishing, tab B switches to the review form by itself.

### 2.4 Narrow screens

1. Make the browser window narrower than 1000 px (or use DevTools' device toolbar at 390 px).
2. Expected:
   - The dark sidebar becomes a top bar with **Inbox / Audit log / Mock CRM** and the
     *Local AI* / *Mock CRM* status lights.
   - The inbox shows only the list. Opening a request shows only that request, with
     **← Back to inbox** at the top.
   - **Audit log** and **Mock CRM** are reachable from the top bar.

### 2.5 Keyboard use of the approval dialog

1. Open a request in **Needs review**. Press `Tab` until **Approve & create task…** is focused,
   then press `Enter`.
2. Expected:
   - The dialog opens with focus on **Cancel**: the safe choice, with a visible focus ring.
   - `Tab` / `Shift+Tab` move only between the dialog's controls and never reach the page
     behind.
   - `Escape` closes the dialog without creating anything, and focus returns to
     **Approve & create task…**.
3. Open it again. It lists Title, the full Description (including *Still missing from
   customer*), Customer, Email, Category, Priority, Due date, Checklist and Reference. This is
   the server-built payload that **Confirm & create task** will send: confirming submits exactly
   the data this preview was built from, even if you edit the form afterwards. Editing while the
   preview is still loading discards it with a notice, and you click Approve again. The preview
   normally returns in milliseconds, so the edit-while-loading case is covered by
   `ReviewForm.test.tsx`.

### 2.6 Explicit approval in the audit history

1. Approve any request.
2. Open **Audit log** and expand the `review.approved` row.
3. Expected: summary *"Human explicitly confirmed CRM task creation…"*. The details include
   `confirmed: true`, the `idempotency_key` and the full `approved_payload`.

### 2.7 Readable errors

- Reset failure: see 2.2.
- Validation errors from the API name the field in plain words, for example
  *"Please fix: Task due date: 2026-02-31 is not a real calendar date"*. In the UI the form's
  own checks usually catch problems first. The server message appears under the form if the
  server still refuses the data.
- Stop the backend and click anything that calls it. The UI says *"Cannot reach the
  WorkflowPilot backend. Is it running on port 8089?"*.

## Finish

Click **Reset demo data** to return to the 18 fresh sample requests. This also deletes the audit
trail you just created.
