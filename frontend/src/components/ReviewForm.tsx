import { useMemo, useRef, useState } from "react";
import {
  DATE_KIND_LABEL,
  FIELD_LABEL,
  TYPE_LABEL,
  URGENCY_LABEL,
  changedFields,
  formatDate,
  toReviewData,
} from "../format";
import {
  DATE_KINDS,
  REQUEST_TYPES,
  URGENCIES,
  type DateKind,
  type Extraction,
  type ExtractionData,
  type KeyDate,
  type ReviewData,
  type TaskPreview,
} from "../types";
import { ConfirmDialog } from "./ConfirmDialog";
import { SourceTag } from "./Badges";

interface Props {
  extraction: Extraction & { data: ExtractionData };
  busy: boolean;
  /** Server dry run: validates the data and returns the exact CRM payload approval would send. */
  onPreview: (data: ReviewData) => Promise<TaskPreview>;
  onApprove: (data: ReviewData, note: string) => Promise<void>;
  onReject: (reason: string) => Promise<void>;
  onRerun: () => void;
}

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** Trim strings, drop empty list items, turn blank optional fields into null. */
export function normalize(d: ReviewData): ReviewData {
  const opt = (s: string | null) => (s && s.trim() ? s.trim() : null);
  return {
    ...d,
    customer_name: opt(d.customer_name),
    customer_company: opt(d.customer_company),
    customer_email: opt(d.customer_email),
    summary: d.summary.trim(),
    key_dates: d.key_dates.map((k) => ({ ...k, label: k.label.trim(), date: k.date || null })),
    required_actions: d.required_actions.map((s) => s.trim()).filter(Boolean),
    missing_details: d.missing_details.map((s) => s.trim()).filter(Boolean),
    due_date: d.due_date || null,
  };
}

/** Recursively freezes a plain-data value, so a snapshot cannot be changed after it is taken. */
export function deepFreeze<T>(value: T): T {
  if (value && typeof value === "object" && !Object.isFrozen(value)) {
    Object.values(value).forEach(deepFreeze);
    Object.freeze(value);
  }
  return value;
}

export function validate(d: ReviewData): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!d.customer_name) errors.customer_name = "Required before a CRM task can be created";
  if (d.summary.length < 3) errors.summary = "Required (at least 3 characters)";
  if (d.customer_email && !EMAIL_RE.test(d.customer_email)) errors.customer_email = "Not a valid email address";
  if (d.key_dates.some((k) => !k.label)) errors.key_dates = "Every date needs a label";
  return errors;
}

export function ReviewForm({ extraction, busy, onPreview, onApprove, onReject, onRerun }: Props) {
  const ai = extraction.data;
  const suggestedDue = extraction.suggested_due_date;
  const aiReview = useMemo(() => normalize(toReviewData(ai, suggestedDue)), [ai, suggestedDue]);
  const [form, setForm] = useState<ReviewData>(() => toReviewData(ai, suggestedDue));
  const [note, setNote] = useState("");
  // The preview shown in the dialog is bound to the exact data it was built from. Confirming
  // submits that snapshot, never the live form, so what was previewed is what is approved.
  const [preview, setPreview] = useState<{ result: TaskPreview; data: ReviewData; note: string } | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewDiscarded, setPreviewDiscarded] = useState(false);
  const approveRef = useRef<HTMLButtonElement>(null);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [touchedSubmit, setTouchedSubmit] = useState(false);

  const clean = useMemo(() => normalize(form), [form]);
  const errors = useMemo(() => validate(clean), [clean]);
  const changed = useMemo(() => changedFields(aiReview, clean), [aiReview, clean]);
  const suggestedFrom = ai.key_dates.find((k) => k.kind === "deadline" && k.date === suggestedDue);
  const hasErrors = Object.keys(errors).length > 0;
  // Latest form values, readable from inside the async preview request.
  const latest = useRef({ clean, note });
  latest.current = { clean, note };

  const set = <K extends keyof ReviewData>(key: K, value: ReviewData[K]) =>
    setForm((f) => ({ ...f, [key]: value }));
  const setDate = (i: number, patch: Partial<KeyDate>) =>
    set("key_dates", form.key_dates.map((k, j) => (j === i ? { ...k, ...patch } : k)));

  const label = (field: string, required = false) => (
    <span className="field-label">
      {FIELD_LABEL[field]}
      {required && <span className="req" aria-hidden> *</span>}
      {changed.includes(field) && <span className="edited-tag">edited</span>}
    </span>
  );
  const err = (field: string) =>
    (touchedSubmit || changed.includes(field)) && errors[field] ? (
      <span className="field-error" role="alert">
        {errors[field]}
      </span>
    ) : null;

  const startApprove = async () => {
    setTouchedSubmit(true);
    setPreviewError(null);
    setPreviewDiscarded(false);
    if (hasErrors) return;
    const snapshot = deepFreeze(structuredClone(clean)); // immutable copy: later edits cannot reach it
    const snapshotKey = JSON.stringify(snapshot);
    setPreviewing(true);
    try {
      const result = await onPreview(snapshot);
      if (JSON.stringify(latest.current.clean) !== snapshotKey) {
        // The reviewer edited the form while the server was building this preview. It no longer
        // describes the form, so it must not become the thing they confirm.
        setPreviewDiscarded(true);
        return;
      }
      setPreview({ result, data: snapshot, note: latest.current.note });
    } catch (e) {
      setPreviewError((e as Error).message);
    } finally {
      setPreviewing(false);
    }
  };

  const confidencePct = Math.round(ai.confidence * 100);

  return (
    <section className="card review" aria-label="AI extraction review">
      <header className="card-head">
        <div>
          <h3>Review AI extraction</h3>
          <p className="muted small">
            Suggested by <code>{extraction.engine}</code> in {(extraction.duration_ms / 1000).toFixed(1)}s
            {extraction.attempts > 1 && ` · ${extraction.attempts} attempts (first output failed validation)`}
          </p>
        </div>
        <div className="head-right">
          <SourceTag kind="real-ai" />
          <div className={`confidence ${confidencePct < 60 ? "low" : ""}`} title="Model's self-reported confidence">
            <span className="small muted">Confidence</span>
            <div className="meter" aria-hidden>
              <span style={{ width: `${confidencePct}%` }} />
            </div>
            <strong>{confidencePct}%</strong>
          </div>
        </div>
      </header>

      <p className="hint">
        AI output is a suggestion. Check every field against the original message, correct anything wrong, then
        approve. Nothing is sent to the CRM until you confirm.
      </p>

      <div className="form-grid">
        <label className="field">
          {label("customer_name", true)}
          <input
            value={form.customer_name ?? ""}
            onChange={(e) => set("customer_name", e.target.value)}
            aria-invalid={!!errors.customer_name}
            placeholder="Not found in message"
          />
          {err("customer_name")}
        </label>
        <label className="field">
          {label("customer_company")}
          <input
            value={form.customer_company ?? ""}
            onChange={(e) => set("customer_company", e.target.value)}
            placeholder="Not found in message"
          />
        </label>
        <label className="field">
          {label("customer_email")}
          <input
            type="email"
            value={form.customer_email ?? ""}
            onChange={(e) => set("customer_email", e.target.value)}
            placeholder="Not found in message"
          />
          {err("customer_email")}
        </label>
        <label className="field">
          {label("request_type")}
          <select value={form.request_type} onChange={(e) => set("request_type", e.target.value as ExtractionData["request_type"])}>
            {REQUEST_TYPES.map((t) => (
              <option key={t} value={t}>
                {TYPE_LABEL[t]}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          {label("urgency")}
          <select value={form.urgency} onChange={(e) => set("urgency", e.target.value as ExtractionData["urgency"])}>
            {URGENCIES.map((u) => (
              <option key={u} value={u}>
                {URGENCY_LABEL[u]}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          {label("due_date")}
          <input type="date" value={form.due_date ?? ""} onChange={(e) => set("due_date", e.target.value || null)} />
          <span className="muted small">
            {suggestedDue
              ? `AI suggestion: deadline “${suggestedFrom?.label ?? suggestedDue}”. Other dates are never used automatically.`
              : "The AI found no deadline. Leave empty for a task without a due date."}
          </span>
        </label>
        <label className="field span-2">
          {label("summary", true)}
          <textarea rows={2} value={form.summary} onChange={(e) => set("summary", e.target.value)} />
          {err("summary")}
        </label>

        <div className="field span-2">
          {label("key_dates")}
          {form.key_dates.length === 0 && <p className="muted small">No dates found.</p>}
          {form.key_dates.map((k, i) => (
            <div className="date-row" key={i}>
              <input
                aria-label={`Date ${i + 1} label`}
                value={k.label}
                onChange={(e) => setDate(i, { label: e.target.value })}
              />
              <input
                aria-label={`Date ${i + 1} value`}
                type="date"
                value={k.date ?? ""}
                onChange={(e) => setDate(i, { date: e.target.value || null })}
              />
              <select
                aria-label={`Date ${i + 1} kind`}
                value={k.kind}
                onChange={(e) => setDate(i, { kind: e.target.value as DateKind })}
              >
                {DATE_KINDS.map((kind) => (
                  <option key={kind} value={kind}>
                    {DATE_KIND_LABEL[kind]}
                  </option>
                ))}
              </select>
              <span className="muted small quote" title="As written in the message">
                {k.original_text ? `“${k.original_text}”` : ""}
                {!k.date && <em className="warn-text"> · no exact date</em>}
              </span>
              <button
                type="button"
                className="btn-icon"
                aria-label={`Remove date ${i + 1}`}
                onClick={() => set("key_dates", form.key_dates.filter((_, j) => j !== i))}
              >
                ×
              </button>
            </div>
          ))}
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() =>
              set("key_dates", [...form.key_dates, { label: "", date: null, kind: "other", original_text: "" }])
            }
          >
            + Add date
          </button>
          {err("key_dates")}
        </div>

        <label className="field">
          {label("required_actions")}
          <textarea
            rows={4}
            value={form.required_actions.join("\n")}
            onChange={(e) => set("required_actions", e.target.value.split("\n"))}
            placeholder="One action per line"
          />
          <span className="muted small">One per line · becomes the CRM task checklist</span>
        </label>
        <label className="field">
          {label("missing_details")}
          <textarea
            rows={4}
            value={form.missing_details.join("\n")}
            onChange={(e) => set("missing_details", e.target.value.split("\n"))}
            placeholder="Nothing missing"
          />
          <span className="muted small">One per line · noted on the task for follow-up</span>
        </label>
        <label className="field span-2">
          <span className="field-label">Reviewer note (optional)</span>
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Saved to the audit log" />
        </label>
      </div>

      {touchedSubmit && hasErrors && (
        <p className="form-error" role="alert">
          Fix the highlighted fields before approving.
        </p>
      )}
      {previewError && (
        <p className="form-error" role="alert">
          The server did not accept this data: {previewError}
        </p>
      )}
      {previewDiscarded && (
        <p className="form-error" role="alert">
          The form changed while the preview was being prepared, so that preview was discarded. Check your
          changes, then click Approve again.
        </p>
      )}

      {rejecting ? (
        <div className="reject-box">
          <label className="field">
            <span className="field-label">Reason for rejecting</span>
            <input autoFocus value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Spam, duplicate of REQ-1004" />
          </label>
          <div className="actions">
            <button className="btn btn-ghost" onClick={() => setRejecting(false)} disabled={busy}>
              Cancel
            </button>
            <button
              className="btn btn-danger"
              disabled={busy || reason.trim().length < 3}
              onClick={() => onReject(reason.trim())}
            >
              Confirm rejection
            </button>
          </div>
        </div>
      ) : (
        <div className="actions">
          <span className="muted small grow">
            {changed.length ? `You changed: ${changed.map((c) => FIELD_LABEL[c]).join(", ")}` : "No corrections yet"}
          </span>
          <button className="btn btn-ghost" onClick={onRerun} disabled={busy}>
            Re-run AI
          </button>
          <button className="btn btn-ghost danger-text" onClick={() => setRejecting(true)} disabled={busy}>
            Reject…
          </button>
          <button ref={approveRef} className="btn btn-primary" onClick={startApprove} disabled={busy || previewing}>
            {previewing ? "Preparing preview…" : "Approve & create task…"}
          </button>
        </div>
      )}

      {preview && (
        <ConfirmDialog
          title="Create task in Mock CRM?"
          confirmLabel="Confirm & create task"
          busy={busy}
          onCancel={() => setPreview(null)}
          returnFocusRef={approveRef}
          onConfirm={async () => {
            await onApprove(preview.data, preview.note);
            setPreview(null);
          }}
        >
          <p>
            This sends exactly one <strong>create task</strong> request with the content below to the{" "}
            <SourceTag kind="simulated" /> mock CRM. The preview was built by the server from your reviewed data.
          </p>
          <dl className="preview">
            <dt>Title</dt>
            <dd>{preview.result.payload.title}</dd>
            <dt>Description</dt>
            <dd>
              <pre className="preview-text">{preview.result.payload.description}</pre>
            </dd>
            <dt>Customer</dt>
            <dd>{[preview.result.payload.customer_name, preview.result.payload.customer_company].filter(Boolean).join(" · ")}</dd>
            <dt>Email</dt>
            <dd>{preview.result.payload.customer_email || "—"}</dd>
            <dt>Category</dt>
            <dd>{TYPE_LABEL[preview.result.payload.category]}</dd>
            <dt>Priority</dt>
            <dd>{URGENCY_LABEL[preview.result.payload.priority]}</dd>
            <dt>Due date</dt>
            <dd>{preview.result.payload.due_date ? formatDate(preview.result.payload.due_date) : "None"}</dd>
            <dt>Checklist</dt>
            <dd>
              {preview.result.payload.checklist.length ? (
                <ul>
                  {preview.result.payload.checklist.map((c, i) => (
                    <li key={i}>{c}</li>
                  ))}
                </ul>
              ) : (
                "—"
              )}
            </dd>
            <dt>Reference</dt>
            <dd>
              <code>{preview.result.payload.external_ref}</code>
            </dd>
          </dl>
          <p className="small muted">
            {preview.result.corrected_fields.length
              ? `Human corrections recorded: ${preview.result.corrected_fields.map((c) => FIELD_LABEL[c] ?? c).join(", ")}`
              : "No corrections: the AI suggestion is approved as-is."}
          </p>
        </ConfirmDialog>
      )}
    </section>
  );
}
