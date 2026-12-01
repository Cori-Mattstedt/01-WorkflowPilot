import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { FIELD_LABEL, TYPE_LABEL, formatDateTime } from "../format";
import type { AuditEvent, RequestDetail as Detail, ReviewData } from "../types";
import { SourceTag, StatusBadge, UrgencyBadge } from "./Badges";
import { ReviewForm } from "./ReviewForm";
import { WorkflowSteps } from "./WorkflowSteps";

interface Props {
  requestId: string;
  aiEngine: string | null;
  onChanged: () => void;
}

export const POLL_MS = 2000;

function useElapsed(running: boolean) {
  const [s, setS] = useState(0);
  useEffect(() => {
    if (!running) return;
    setS(0);
    const t = setInterval(() => setS((x) => x + 1), 1000);
    return () => clearInterval(t);
  }, [running]);
  return s;
}

export function RequestDetail({ requestId, aiEngine, onChanged }: Props) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [busy, setBusy] = useState<null | "extract" | "approve" | "reject" | "retry">(null);
  const [error, setError] = useState<string | null>(null);
  const elapsed = useElapsed(busy === "extract");

  const load = useCallback(async () => {
    const [d, ev] = await Promise.all([api.getRequest(requestId), api.audit(requestId)]);
    setDetail(d);
    setEvents(ev);
    return d;
  }, [requestId]);

  useEffect(() => {
    setDetail(null);
    setError(null);
    load().catch((e: Error) => setError(e.message));
  }, [load]);

  // Work started before a page reload (or in another tab) is still running on the server:
  // poll until it settles so the page never shows a stale "in progress" state.
  const serverBusy =
    !busy &&
    !!detail &&
    (detail.status === "extracting" || detail.status === "approved" || detail.action?.status === "pending");
  const lastStatus = detail ? `${detail.status}/${detail.action?.status ?? ""}` : "";
  useEffect(() => {
    if (!serverBusy) return;
    const t = setInterval(() => {
      load()
        .then((d) => {
          if (`${d.status}/${d.action?.status ?? ""}` !== lastStatus) onChanged();
        })
        .catch(() => undefined);
    }, POLL_MS);
    return () => clearInterval(t);
  }, [serverBusy, lastStatus, load, onChanged]);

  const run = async (kind: NonNullable<typeof busy>, fn: () => Promise<Detail>) => {
    setBusy(kind);
    setError(null);
    try {
      setDetail(await fn());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
      onChanged();
      api.audit(requestId).then(setEvents).catch(() => undefined);
    }
  };

  if (!detail) {
    return <div className="detail-empty">{error ? <p className="form-error">{error}</p> : <p className="muted">Loading…</p>}</div>;
  }

  const ex = detail.extraction;
  const status = busy === "extract" ? "extracting" : detail.status;

  return (
    <article className="detail" aria-label={`Request ${detail.id}`}>
      <header className="detail-head">
        <div className="detail-meta">
          <code className="req-id">{detail.id}</code>
          <StatusBadge status={status} />
          <UrgencyBadge urgency={detail.urgency} />
          {detail.request_type && <span className="type-tag">{TYPE_LABEL[detail.request_type]}</span>}
          {detail.classification_source && (
            <span
              className={`class-source class-${detail.classification_source}`}
              title={
                detail.classification_source === "human"
                  ? "Urgency and type as approved by the reviewer"
                  : "Urgency and type as suggested by the AI — not yet reviewed"
              }
            >
              {detail.classification_source === "human" ? "Human-approved" : "AI suggestion"}
            </span>
          )}
        </div>
        <h2>{detail.subject}</h2>
        <p className="muted">
          From <strong>{detail.sender_name ?? "Unknown sender"}</strong> &lt;{detail.sender_email ?? "no address"}&gt; ·{" "}
          {detail.channel === "web_form" ? "Web form" : "Email"} · {formatDateTime(detail.received_at)}
        </p>
        <WorkflowSteps status={status} />
      </header>

      <section className="card message">
        <h3 className="card-label">Original message</h3>
        <pre className="message-body">{detail.body}</pre>
      </section>

      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}

      {(status === "new" || status === "extracting") && (
        <section className="card cta">
          <div>
            <h3>Extract structured data with AI</h3>
            <p className="muted">
              Sends this message to the local model <code>{aiEngine ?? "Ollama"}</code>. Inference runs on this machine; the
              output is validated against the extraction schema before you see it.
            </p>
          </div>
          <button
            className="btn btn-primary"
            disabled={!!busy || status === "extracting"}
            onClick={() => run("extract", () => api.extract(detail.id))}
          >
            {busy === "extract"
              ? `Running model… ${elapsed}s`
              : status === "extracting"
                ? "Extraction in progress…"
                : "Run AI extraction"}
          </button>
        </section>
      )}

      {(status === "extraction_failed" || (status === "needs_review" && !ex?.valid)) && ex && (
        <section className="card failure" role="alert">
          <h3>AI extraction failed — nothing was sent anywhere</h3>
          <p className="muted small">
            {ex.engine} · {ex.attempts} attempt(s) · {(ex.duration_ms / 1000).toFixed(1)}s
          </p>
          <ul className="error-list">
            {ex.errors.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
          {ex.raw_output && (
            <details>
              <summary>Raw model output</summary>
              <pre className="raw">{ex.raw_output}</pre>
            </details>
          )}
          <div className="actions">
            <button
              className="btn btn-ghost danger-text"
              disabled={!!busy}
              onClick={() => run("reject", () => api.reject(detail.id, "Rejected after failed AI extraction"))}
            >
              Reject request
            </button>
            <button className="btn btn-primary" disabled={!!busy} onClick={() => run("extract", () => api.extract(detail.id))}>
              Retry extraction
            </button>
          </div>
        </section>
      )}

      {status === "needs_review" && ex?.valid && ex.data && (
        <ReviewForm
          key={ex.id}
          extraction={{ ...ex, data: ex.data }}
          busy={!!busy}
          onRerun={() => run("extract", () => api.extract(detail.id))}
          onPreview={(data: ReviewData) => api.previewTask(detail.id, data)}
          onApprove={(data: ReviewData, note: string) => run("approve", () => api.approve(detail.id, data, note))}
          onReject={(reason: string) => run("reject", () => api.reject(detail.id, reason))}
        />
      )}

      {detail.action && (status === "completed" || status === "action_failed" || status === "approved") && (
        <section className={`card outcome ${detail.action.status}`}>
          <header className="card-head">
            <h3>
              {detail.action.status === "succeeded"
                ? `CRM task ${detail.action.external_id} created`
                : detail.action.status === "failed"
                  ? "CRM action failed"
                  : status === "action_failed"
                    ? "Retrying CRM call…"
                    : "Creating CRM task…"}
            </h3>
            <SourceTag kind="simulated" />
          </header>
          {detail.action.status === "failed" && (
            <>
              <p className="error-text">{detail.action.last_error}</p>
              <p className="muted small">
                The approval is saved. Retrying reuses idempotency key <code>{detail.action.idempotency_key}</code>, so
                the CRM cannot create a duplicate.
              </p>
            </>
          )}
          <dl className="kv">
            <dt>Attempts</dt>
            <dd>{detail.action.attempts}</dd>
            <dt>Idempotency key</dt>
            <dd>
              <code>{detail.action.idempotency_key}</code>
            </dd>
            {detail.review && (
              <>
                <dt>Human corrections</dt>
                <dd>
                  {detail.review.corrected_fields.length
                    ? detail.review.corrected_fields.map((f) => FIELD_LABEL[f] ?? f).join(", ")
                    : "None — AI suggestion approved as-is"}
                </dd>
              </>
            )}
            <dt>Task title</dt>
            <dd>{String(detail.action.payload.title ?? "")}</dd>
          </dl>
          {detail.action.status === "failed" && (
            <div className="actions">
              <button className="btn btn-primary" disabled={!!busy} onClick={() => run("retry", () => api.retryAction(detail.id))}>
                {busy === "retry" ? "Retrying…" : "Retry CRM action"}
              </button>
            </div>
          )}
        </section>
      )}

      {status === "rejected" && detail.review && (
        <section className="card outcome rejected">
          <h3>Rejected by reviewer</h3>
          <p>{detail.review.note}</p>
          <p className="muted small">No external action was taken.</p>
        </section>
      )}

      <section className="card timeline-card">
        <h3 className="card-label">History for {detail.id}</h3>
        {events.length === 0 ? (
          <p className="muted small">No events yet.</p>
        ) : (
          <ol className="timeline">
            {events.map((e) => (
              <li key={e.id} className={`tl-item actor-${e.actor}`}>
                <span className="tl-dot" aria-hidden />
                <div>
                  <div className="tl-summary">{e.summary}</div>
                  <div className="muted small">
                    {formatDateTime(e.created_at)} · {e.actor} · <code>{e.event_type}</code>
                  </div>
                </div>
              </li>
            ))}
          </ol>
        )}
      </section>
    </article>
  );
}
