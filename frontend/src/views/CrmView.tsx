import { useEffect, useState } from "react";
import { api } from "../api";
import { SourceTag, UrgencyBadge } from "../components/Badges";
import { formatDate, formatDateTime } from "../format";
import type { CrmTask } from "../types";

interface Props {
  outage: boolean;
  onOutageChange: () => void;
  onOpenRequest: (id: string) => void;
}

export function CrmView({ outage, onOutageChange, onOpenRequest }: Props) {
  const [tasks, setTasks] = useState<CrmTask[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.crmTasks().then(setTasks, (e: Error) => setError(e.message));
  }, []);

  const toggle = async () => {
    try {
      await api.setCrmOutage(!outage);
      onOutageChange();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="page">
      <div className="callout">
        <SourceTag kind="simulated" />
        <p>
          This is a <strong>simulated</strong> ticketing system bundled with the demo (API docs at{" "}
          <a href="/mock-crm/docs" target="_blank" rel="noreferrer">
            /mock-crm/docs
          </a>
          ). WorkflowPilot calls it over HTTP exactly as it would a real vendor API.
        </p>
        <label className="toggle">
          <input type="checkbox" checked={outage} onChange={toggle} />
          <span>Simulate CRM outage (returns HTTP 503)</span>
        </label>
      </div>
      {error && <p className="form-error">{error}</p>}
      {tasks && tasks.length === 0 && (
        <p className="muted pad">No tasks yet. Approve a reviewed request in the Inbox to create one.</p>
      )}
      <div className="task-grid">
        {tasks?.map((t) => (
          <article key={t.id} className="card task">
            <header className="task-head">
              <code className="req-id">{t.id}</code>
              <UrgencyBadge urgency={t.priority} />
              <span className="type-tag">{t.category.replace(/_/g, " ")}</span>
            </header>
            <h3>{t.title}</h3>
            <p className="muted small">
              {t.customer_name}
              {t.customer_company && ` · ${t.customer_company}`}
              {t.customer_email && ` · ${t.customer_email}`}
            </p>
            {t.checklist.length > 0 && (
              <ul className="checklist">
                {t.checklist.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            )}
            <footer className="task-foot small muted">
              <span>Due {formatDate(t.due_date)}</span>
              <span>Created {formatDateTime(t.created_at)}</span>
              {t.external_ref && (
                <button className="link" onClick={() => onOpenRequest(t.external_ref!)}>
                  {t.external_ref}
                </button>
              )}
            </footer>
          </article>
        ))}
      </div>
    </div>
  );
}
