# WorkflowPilot — Independent post-fix engineering audit

**Date:** 2026-12-01 (America/New_York)  
**Audited HEAD:** `6d3d75ae27bd3819d9ac2d0df7521a700fbe1306` — Harden workflow after independent audit (M1.5)  
**Final verdict: LOCAL DEMO READY.** Most repairs are verified. Two narrow, reproducible defects remain before unconditional employer-showcase sign-off. Public source publication and public application hosting are assessed separately below.

## 1. Original findings and resolution status

Reviewed the [original audit](2026-11-30_WorkflowPilot_Codex_PreFix_Audit.md), current implementation, tests, README, architecture, manual-test script, and M1.5 remediation records in [FEATURE_PLAN.md](../FEATURE_PLAN.md) and [STATUS.md](../STATUS.md). No separately named remediation log was present. Owner-recorded manual results were treated as supporting evidence, not substituted for independent checks.

| Original finding | Status | Current evidence / remaining limitation |
|---|---|---|
| C1: AI classification overrides human corrections | RESOLVED | Both list/detail use approved review data; regression tests pass. Live UI changed High to Medium and displayed Human-approved; CRM priority was Medium. |
| C2: Earliest arbitrary date becomes task deadline | RESOLVED | Payload uses explicit reviewer `due_date`; deadline-only suggestion is separate. Tests cover clearing/overriding it. Live HTTP approval preserved the selected 2026-12-09 date. |
| C3: Invalid dates, omitted keys, whitespace, coerced confirmation, unknown fields | PARTIALLY RESOLVED | Calendar/required-key/whitespace/StrictBool fixes are real and tested. Approval/preview top-level unknown keys are refused. Model extra keys are intentionally discarded; nested `KeyDate` extras remain ignored. This residual sanitization policy is not a showcase blocker. |
| C4: Retry violates documented state machine | RESOLVED | Central `TRANSITIONS` matches AGENTS.md in a passing test. Retry claims the action without returning the request to approved. |
| C5: Interrupted extraction/action remains stuck | RESOLVED | Startup recovery and safe replay tests pass for extraction, first CRM call, and retry. Supported deployment remains one backend process per database. |
| C6: Malformed CRM replies escape handling | RESOLVED | Response shape/id validation and controlled error handling exist; malformed/status/error/client-exception and timeout-after-create tests pass. |
| C7: Narrow-screen navigation disappears | RESOLVED | Top navigation and list/detail back control implemented. Independently navigated Inbox, Audit log and Mock CRM at 390px. |
| C8a: Reset errors are invisible | RESOLVED | Error banner and frontend regression test pass. |
| C8b: In-progress page never refreshes | RESOLVED | Polling for extracting/approved/pending states implemented and tested. |
| C8c: Modal lacks keyboard containment | RESOLVED | Component tests pass; live Shift+Tab/Tab wrapped between controls, and Escape restored opener focus. |
| C8d: Confirmation omits the full payload | PARTIALLY RESOLVED | Server-built description/checklist/date preview works normally. A new pending-preview edit race can invalidate preview/submission equality; see section 3. |
| C9: Non-default CRM configuration misleads UI | UNRESOLVED | Remote mode still displays/controls the bundled mock. Explicitly disclosed in STATUS.md; default mock mode works. |
| Launch/build previously unverified; Node prerequisite inaccurate | PARTIALLY RESOLVED | Independent isolated launch, HTTP/browser checks and build passed; Node requirement corrected. Clean dependency installation and the exact default-port launcher were not rerun. |
| Missing regression/coverage evidence | PARTIALLY RESOLVED | 109 backend and 33 frontend tests now pass, with substantial regression coverage. No measured line/branch coverage or persistent browser E2E suite. |
| D1–D2: Unauthenticated writes / no explicit origin protection | UNRESOLVED | Intentional localhost-only design; prevents unrestricted public hosting, not source publication. CORS is not authorization. |
| D3: Confirmation absent from audit record | RESOLVED | `confirmed: true`, approved payload and idempotency key are persisted; passing tests and live HTTP verification. |
| D4: “Append-only” history can be reset; direct mock calls unaudited | PARTIALLY RESOLVED | Accurately qualified in STATUS.md. Reset still deletes history; direct mock task/outage calls remain outside workflow auditing. |
| D5: Reset uncoordinated with in-flight work | PARTIALLY RESOLVED | Existing busy-work guard and stale-result discard work, but check/delete are not atomic. Deterministic race reproduced; section 3. |
| D6: Mock task ID/idempotency concurrency fragility | UNRESOLVED | COUNT-based IDs and lookup/insert remain. Disclosed single-user simulation limitation; sequential and lost-response retries pass. |
| D7: No extraction resource/rate controls | UNRESOLVED | Local single-user limitation; relevant to public hosting. |
| D8: Dependency reproducibility | PARTIALLY RESOLVED | Frontend lockfile and corrected Node requirement exist; backend minimum-only requirements remain unpinned. |
| Fixture-only intake, simulated CRM, missing webhook/customer sync | UNRESOLVED | Accurately disclosed roadmap/simulation boundaries. No email connector, webhook/deduplication/signature endpoint, or real vendor integration. Not required to demonstrate the declared M1/M1.5 slice. |
| Audit pagination/search limits; no AI-free mode | UNRESOLVED | Newest 500 events filtered locally; Ollama remains necessary. Documented limitations. |
| No labeled accuracy evaluation, CI, license, screenshots/video | UNRESOLVED | Remain packaging/roadmap gaps, not prerequisites for closing these two correctness defects. Schema validity is not accuracy; model confidence is uncalibrated. |

## 2. Actual verification evidence

No packages installed; no application source, Git refs/history, or owner demo records changed. Existing tests use temporary SQLite fixtures. Running checks used a separate temporary database and loopback ports **8090/5190**, with the default simulated CRM. Temporary servers and diagnostic files were stopped/removed afterward.

| Check | Result |
|---|---|
| Backend: `.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider` from backend | **109 passed**, 6.31s. Initial restricted-environment API run stalled; a fresh unrestricted run completed successfully. |
| Frontend: `npm.cmd test` | **33 passed**, six files, 6.54s. README/STATUS still say 32: a minor stale count. |
| Frontend: `npm.cmd run build` | **Passed** TypeScript check and Vite production build. |
| Real Ollama, `qwen2.5:7b-instruct` | REQ-1001 schema-valid in 9.1s; REQ-1002 in 6.59s, one attempt. These are two samples, not an accuracy benchmark. |
| Offline AI path | Before starting Ollama, live UI reached extraction_failed with readable ConnectError and audit events. No task created. |
| Review → preview → confirm → mock task | Passed in browser; correction visible as Human-approved. Full description shown; cancellation and keyboard checks passed. |
| HTTP validation | False confirmation: 400. String confirmation, impossible date and whitespace summary: 422. Double approval: 409. |
| Outage/retry | action_failed → action_failed → completed; three attempts, one task, same idempotency key. Preview equaled persisted action; explicit confirmation audited. |
| Rejection and persistence | Rejection created no task. After isolated backend restart, two completed requests, one rejected request and exactly two tasks persisted. Main/mock API docs and frontend proxy responded successfully. |
| Additional preview timing diagnostic | **Failed equality assertion**, reproducing new regression R1 below. Disposable test outside repository source; not part of the 33 existing frontend tests. |
| Additional reset interleaving diagnostic | **Reproduced R2** below on its own temporary database. |

Owner database SHA-256 before/after was identical: `A6DEF0CB93C160994D48D5E9B165E993C6A01B804C1EF5ADCE32D78D2C95C20C`.

## 3. Remaining material defects and new regressions

**R1 — Medium, new regression: confirmation can submit data different from its preview.**

In [ReviewForm.tsx](../../frontend/src/components/ReviewForm.tsx#L101), preview starts with `clean`, but fields remain editable during the request. Confirmation later calls `onApprove(clean, note)` using current form state ([line 342](../../frontend/src/components/ReviewForm.tsx#L342)). A controlled component diagnostic delayed preview completion, edited Summary, displayed the original preview, then confirmed:

```text
Preview displayed: All three front-desk printers are offline.
Data submitted:    Changed while preview was loading.
```

The explicit confirmation gate still executes, but the promised exact-payload review guarantee is broken. Existing tests cover edits before preview, not during it.

**R2 — Medium, incomplete original repair: reset's busy check and deletion can race.**

[reset_demo()](../../backend/app/services/workflow.py#L146) reads busy work before its first write transaction. A separate extraction can commit between that read and deletion. A deterministic harness paused reset immediately before its first DELETE, started an extraction, then resumed reset. Observed:

```text
Request before deletion: extracting
Reset result:            success, 18 samples reloaded
Request after reset:     new
```

The late extraction result was correctly discarded, limiting damage, but active work was nevertheless erased. This can occur within one backend process with overlapping requests; it does not require unsupported multiple backend processes.

No critical credential exposure or failure of the ordinary default workflow was found. The two medium defects above prevent unconditional live-showcase sign-off. No other material new regression was established.

## 4. Repository hygiene and public-release assessment

- Working tree was clean at start; no tracked application changes resulted from checks.
- Remote HEAD and `refs/heads/master` both equal the audited HEAD, verified with read-only `git ls-remote`; no fetch/push/ref updates performed.
- Reviewed **3 reachable commits / 91 unique historical blobs**. Targeted credential-pattern scan found no private keys, AWS/GitHub/OpenAI-style keys or credential-bearing HTTP URLs. No tracked `.env`, database or private-key file paths were found. Source data inspected is fictional. This is bounded evidence, not an exhaustive secret-scanning certification or review of GitHub issues/logs/artifacts.
- Anonymous GitHub repository metadata returned **404**. Push/publication to the configured origin is verified; anonymous recruiter access/public visibility is **not confirmed**. Verify accessibility before sharing the link.
- **Public source repository:** no sensitive-application-data publication blocker found in audited reachable history. Two correctness fixes remain for portfolio release-quality sign-off. No evidence requires removing the repository from GitHub.
- **Public interactive hosting:** **not ready**. Unauthenticated destructive/mutation endpoints, missing origin/resource protections, shared local state and development-server delivery remain. Keep loopback-only; public hosting is outside this release scope.
- **Honest portfolio positioning:** real local AI inference, validation, human review and SQLite/audit persistence; simulated ticketing API and fictional intake. No claim of complete webhook intake, real SaaS integration, production readiness or measured extraction accuracy is supported.

## 5. Minimum required before an unrestricted employer showcase

1. Bind confirmation to the immutable reviewed-data snapshot that produced the displayed preview, or reliably invalidate/rebuild the preview when that snapshot changes. Add one delayed-preview/edit regression test.
2. Make reset's busy check and deletions atomic relative to workflow claims. Add one deterministic interleaving test proving reset cannot erase newly started work.

Then rerun existing pytest/Vitest/build checks and the affected manual paths. Correct the stale frontend test count when documenting those results. Verify anonymous repository access if recruiters should browse without credentials.

No additional features, authentication system, real SaaS connector, webhook milestone, evaluation project or infrastructure work is required to close this audit's local portfolio scope.

**Final verdict: LOCAL DEMO READY — guided localhost demonstration is supported by fresh evidence; two focused repairs remain for unconditional portfolio release sign-off. Public repository publication is distinct from, and substantially safer than, public interactive hosting.**
