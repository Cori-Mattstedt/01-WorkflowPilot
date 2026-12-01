import { useMemo, useState } from "react";
import { StatusBadge, UrgencyBadge } from "../components/Badges";
import { RequestDetail } from "../components/RequestDetail";
import { formatDateTime } from "../format";
import type { RequestStatus, RequestSummary } from "../types";

const FILTERS: { key: string; label: string; match: (s: RequestStatus) => boolean }[] = [
  { key: "all", label: "All", match: () => true },
  { key: "todo", label: "To process", match: (s) => s === "new" || s === "extraction_failed" },
  { key: "review", label: "Needs review", match: (s) => s === "needs_review" },
  { key: "issues", label: "Failed", match: (s) => s === "action_failed" || s === "extraction_failed" },
  { key: "done", label: "Done", match: (s) => s === "completed" || s === "rejected" },
];

interface Props {
  requests: RequestSummary[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  /** Narrow screens show either the list or the open request; this returns to the list. */
  onBack: () => void;
  onChanged: () => void;
  aiEngine: string | null;
}

export function InboxView({ requests, selectedId, onSelect, onBack, onChanged, aiEngine }: Props) {
  const [filter, setFilter] = useState("all");
  const active = FILTERS.find((f) => f.key === filter)!;
  const visible = useMemo(() => requests.filter((r) => active.match(r.status)), [requests, active]);

  return (
    <div className={`inbox ${selectedId ? "has-selection" : ""}`}>
      <aside className="list-pane" aria-label="Incoming requests">
        <div className="filters" role="group" aria-label="Filter requests by status">
          {FILTERS.map((f) => {
            const count = requests.filter((r) => f.match(r.status)).length;
            return (
              <button
                key={f.key}
                aria-pressed={f.key === filter}
                className={`chip ${f.key === filter ? "chip-on" : ""}`}
                onClick={() => setFilter(f.key)}
              >
                {f.label} <span className="chip-count">{count}</span>
              </button>
            );
          })}
        </div>
        <ul className="req-list">
          {visible.map((r) => (
            <li key={r.id}>
              <button
                className={`req-item ${r.id === selectedId ? "selected" : ""} ${r.status === "new" ? "unread" : ""}`}
                onClick={() => onSelect(r.id)}
                aria-current={r.id === selectedId}
              >
                <div className="req-row">
                  <span className="req-from">{r.sender_name ?? r.sender_email ?? "Unknown"}</span>
                  <span className="req-time">{formatDateTime(r.received_at)}</span>
                </div>
                <div className="req-subject">{r.subject}</div>
                <div className="req-row">
                  <code className="req-id small">{r.id}</code>
                  <span className="req-badges">
                    <UrgencyBadge urgency={r.urgency} />
                    <StatusBadge status={r.status} />
                  </span>
                </div>
              </button>
            </li>
          ))}
          {visible.length === 0 && <li className="muted small pad">Nothing here.</li>}
        </ul>
      </aside>
      <section className="detail-pane">
        {selectedId ? (
          <>
            <button type="button" className="btn btn-ghost btn-sm back-link" onClick={onBack}>
              ← Back to inbox
            </button>
            <RequestDetail key={selectedId} requestId={selectedId} aiEngine={aiEngine} onChanged={onChanged} />
          </>
        ) : (
          <div className="detail-empty">
            <div className="empty-illustration" aria-hidden>
              ✉
            </div>
            <h2>Select a request</h2>
            <p className="muted">
              Pick an incoming message on the left, run local AI extraction, review the result, and approve it to create a
              task in the mock CRM.
            </p>
          </div>
        )}
      </section>
    </div>
  );
}
