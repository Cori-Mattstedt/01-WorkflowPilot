import { STATUS_LABEL, URGENCY_LABEL } from "../format";
import type { RequestStatus, Urgency } from "../types";

export function StatusBadge({ status }: { status: RequestStatus }) {
  return <span className={`badge status-${status}`}>{STATUS_LABEL[status]}</span>;
}

export function UrgencyBadge({ urgency }: { urgency: Urgency | null }) {
  if (!urgency) return null;
  return (
    <span className={`urgency urgency-${urgency}`}>
      <span className="urgency-dot" aria-hidden />
      {URGENCY_LABEL[urgency]}
    </span>
  );
}

export function SourceTag({ kind }: { kind: "real-ai" | "simulated" | "human" }) {
  const text = { "real-ai": "Local AI · Ollama", simulated: "Simulated API", human: "Human decision" }[kind];
  return <span className={`source-tag source-${kind}`}>{text}</span>;
}
