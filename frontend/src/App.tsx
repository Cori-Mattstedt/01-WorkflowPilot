import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { Health, RequestSummary } from "./types";
import { AuditView } from "./views/AuditView";
import { CrmView } from "./views/CrmView";
import { InboxView } from "./views/InboxView";

type View = "inbox" | "audit" | "crm";

const TITLES: Record<View, { title: string; sub: string }> = {
  inbox: { title: "Request inbox", sub: "Incoming customer emails and web forms for 19-AI-89" },
  audit: { title: "Audit log", sub: "Every AI suggestion, human decision and external call" },
  crm: { title: "Mock CRM", sub: "Tasks created after human approval" },
};

export default function App() {
  const [view, setView] = useState<View>("inbox");
  const [requests, setRequests] = useState<RequestSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [resetError, setResetError] = useState<string | null>(null);
  const [resetting, setResetting] = useState(false);
  const [viewKey, setViewKey] = useState(0);

  const refresh = useCallback(async () => {
    try {
      const [reqs, h] = await Promise.all([api.listRequests(), api.health()]);
      setRequests(reqs);
      setHealth(h);
      setBackendError(null);
    } catch (e) {
      setBackendError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(() => api.health().then(setHealth).catch(() => undefined), 15000);
    return () => clearInterval(t);
  }, [refresh]);

  const openRequest = (id: string) => {
    setSelectedId(id);
    setView("inbox");
  };

  const resetDemo = async () => {
    if (!window.confirm("Reset the demo? This deletes all extractions, reviews, audit events and mock CRM tasks, then reloads the 18 sample requests.")) return;
    setResetError(null);
    setResetting(true);
    try {
      await api.resetDemo();
      setSelectedId(null);
      setViewKey((k) => k + 1);
    } catch (e) {
      setResetError(`Demo reset failed: ${(e as Error).message}`);
    } finally {
      setResetting(false);
      refresh();
    }
  };

  const reviewCount = requests.filter((r) => r.status === "needs_review").length;
  const failedCount = requests.filter((r) => r.status === "action_failed").length;
  const aiOk = health?.ai.reachable && health.ai.model_available;

  return (
    <div className="shell">
      <nav className="sidebar" aria-label="Main navigation">
        <div className="brand">
          <div className="brand-mark" aria-hidden>
            <svg viewBox="0 0 32 32" width="28" height="28">
              <rect width="32" height="32" rx="7" fill="#17304f" />
              <path d="M8 17l5 5 11-12" stroke="#34d1bf" strokeWidth="3.2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
          <div>
            <div className="brand-name">WorkflowPilot</div>
            <div className="brand-org">19-AI-89 Operations</div>
          </div>
        </div>

        <ul className="nav">
          <li>
            <button
              className={view === "inbox" ? "active" : ""}
              aria-current={view === "inbox" ? "page" : undefined}
              onClick={() => setView("inbox")}
            >
              <span>Inbox</span>
              {reviewCount > 0 && <span className="nav-count" title="Needs review">{reviewCount}</span>}
              {failedCount > 0 && <span className="nav-count warn" title="Failed actions">{failedCount}</span>}
            </button>
          </li>
          <li>
            <button
              className={view === "audit" ? "active" : ""}
              aria-current={view === "audit" ? "page" : undefined}
              onClick={() => setView("audit")}
            >
              <span>Audit log</span>
            </button>
          </li>
          <li>
            <button
              className={view === "crm" ? "active" : ""}
              aria-current={view === "crm" ? "page" : undefined}
              onClick={() => setView("crm")}
            >
              <span>Mock CRM</span>
            </button>
          </li>
        </ul>

        <div className="system">
          <div className="system-title">System</div>
          <div className="sys-row" title={health?.ai.engine}>
            <span className={`dot ${health ? (aiOk ? "ok" : "bad") : ""}`} />
            <div>
              <div>Local AI {health && !aiOk && "— offline"}</div>
              <div className="sys-sub">{health?.ai.model ?? "checking…"}</div>
            </div>
            <span className="pill real">REAL</span>
          </div>
          <div className="sys-row">
            <span className={`dot ${health ? (health.crm.outage ? "bad" : "ok") : ""}`} />
            <div>
              <div>Mock CRM {health?.crm.outage && "— outage"}</div>
              <div className="sys-sub">{health?.crm.mode ?? "checking…"}</div>
            </div>
            <span className="pill sim">SIM</span>
          </div>
        </div>
      </nav>

      <div className="main">
        <div className="demo-banner" role="note">
          <strong>DEMO MODE</strong> · 19-AI-89 and every customer, request and email address shown are fictional sample
          data. AI extraction is real (local Ollama); the CRM is simulated.
          <button className="btn btn-ghost btn-sm" onClick={resetDemo} disabled={resetting}>
            {resetting ? "Resetting…" : "Reset demo data"}
          </button>
        </div>
        <header className="topbar">
          <div>
            <h1>{TITLES[view].title}</h1>
            <p className="muted">{TITLES[view].sub}</p>
          </div>
        </header>

        {backendError && (
          <div className="form-error banner-error" role="alert">
            {backendError}
          </div>
        )}
        {resetError && (
          <div className="form-error banner-error" role="alert">
            {resetError}
          </div>
        )}
        {health && !aiOk && (
          <div className="warn-banner" role="status">
            Ollama is {health.ai.reachable ? `running but model "${health.ai.model}" is not installed` : "not reachable"}.
            Start Ollama {health.ai.reachable ? `and run: ollama pull ${health.ai.model}` : "(ollama serve)"} — extraction
            will fail safely until then.
          </div>
        )}

        <div className="content" key={viewKey}>
          {view === "inbox" && (
            <InboxView
              requests={requests}
              selectedId={selectedId}
              onSelect={setSelectedId}
              onBack={() => setSelectedId(null)}
              onChanged={refresh}
              aiEngine={health?.ai.engine ?? null}
            />
          )}
          {view === "audit" && <AuditView onOpenRequest={openRequest} />}
          {view === "crm" && (
            <CrmView outage={health?.crm.outage ?? false} onOutageChange={refresh} onOpenRequest={openRequest} />
          )}
        </div>
      </div>
    </div>
  );
}
