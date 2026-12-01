import { Fragment, useEffect, useState } from "react";
import { api } from "../api";
import { formatDateTime } from "../format";
import type { AuditEvent } from "../types";

export function AuditView({ onOpenRequest }: { onOpenRequest: (id: string) => void }) {
  const [events, setEvents] = useState<AuditEvent[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<number | null>(null);

  useEffect(() => {
    api.audit().then(setEvents, (e: Error) => setError(e.message));
  }, []);

  const q = query.trim().toLowerCase();
  const rows = (events ?? []).filter(
    (e) => !q || [e.request_id, e.event_type, e.actor, e.summary].some((v) => v?.toLowerCase().includes(q)),
  );

  return (
    <div className="page">
      <div className="page-toolbar">
        <p className="muted">
          Append-only history of every extraction, human decision and external action. Newest first.
        </p>
        <input
          className="search"
          placeholder="Filter by request, event, actor…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Filter audit events"
        />
      </div>
      {error && <p className="form-error">{error}</p>}
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Request</th>
              <th>Actor</th>
              <th>Event</th>
              <th>Summary</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((e) => (
              <Fragment key={e.id}>
                <tr className="clickable" onClick={() => setOpen(open === e.id ? null : e.id)}>
                  <td className="nowrap">{formatDateTime(e.created_at)}</td>
                  <td>
                    {e.request_id ? (
                      <button
                        className="link"
                        onClick={(ev) => {
                          ev.stopPropagation();
                          onOpenRequest(e.request_id!);
                        }}
                      >
                        {e.request_id}
                      </button>
                    ) : (
                      <span className="muted">—</span>
                    )}
                  </td>
                  <td>
                    <span className={`actor actor-${e.actor}`}>{e.actor}</span>
                  </td>
                  <td>
                    {/* Keyboard-reachable toggle; clicking anywhere on the row does the same. */}
                    <button
                      type="button"
                      className="link"
                      aria-expanded={open === e.id}
                      title={open === e.id ? "Hide details" : "Show details"}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        setOpen(open === e.id ? null : e.id);
                      }}
                    >
                      <span aria-hidden>{open === e.id ? "▾ " : "▸ "}</span>
                      <code>{e.event_type}</code>
                    </button>
                  </td>
                  <td>{e.summary}</td>
                </tr>
                {open === e.id && (
                  <tr className="details-row">
                    <td colSpan={5}>
                      <pre className="raw">{JSON.stringify(e.details, null, 2)}</pre>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
            {events && rows.length === 0 && (
              <tr>
                <td colSpan={5} className="muted">
                  No events.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
