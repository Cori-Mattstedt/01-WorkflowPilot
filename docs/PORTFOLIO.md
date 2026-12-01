# WorkflowPilot — portfolio summary

**One line:** an AI-assisted business-request intake workflow in which a local LLM extracts
structured data, and a person corrects and explicitly approves it before anything is written to a
(simulated) CRM — with every step audited.

**Description (≈ 70 words):** Built a full-stack AI workflow application with React/TypeScript,
FastAPI and SQLite. A local LLM (Ollama, qwen2.5 7B) turns free-text customer requests into
schema-validated data; untrusted output is retried once and never acted on if invalid. A human
review-and-approval gate, a server-built action preview, an idempotent CRM integration (simulated),
crash recovery and a complete audit trail make AI output safe to act on. 148 automated tests and a
reproducible, assertion-backed browser demonstration.

**What it demonstrates**

- Applied AI engineering: structured extraction with JSON-schema-constrained local inference,
  validation, repair retry, and honest handling of model limitations.
- Human-in-the-loop design: corrections become authoritative, explicit confirmation, exact preview of
  the external action, full audit history.
- Integration reliability: idempotency keys, controlled failure and safe retry, state machine
  enforced against its documentation, recovery of interrupted work, race-free reset.
- Engineering practice: two independent audits with documented remediation, regression tests for
  every fix, reproducible demo with machine-checked evidence.

**Stack:** React 19 · TypeScript · Vite · FastAPI · Pydantic v2 · HTTPX · SQLite · Ollama ·
pytest · Vitest · Testing Library · Playwright

**Honest scope:** local single-user demo; the CRM/ticketing API is simulated and all data is
fictional; no authentication; not production-ready; webhook intake is not built yet.

**Links:** [README](../README.md) · [narrated demo video](media/demo-narrated.mp4) · [how the demo is made](DEMO.md) ·
[architecture](ARCHITECTURE.md) · [status and limitations](STATUS.md) · audits in [`audits/`](audits/)
