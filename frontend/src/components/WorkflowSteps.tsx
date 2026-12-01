import type { RequestStatus } from "../types";

type StepState = "done" | "active" | "failed" | "todo" | "skipped";

const STEPS = ["Received", "AI extraction", "Human review", "CRM action"] as const;

function states(status: RequestStatus): StepState[] {
  switch (status) {
    case "new":
      return ["done", "active", "todo", "todo"];
    case "extracting":
      return ["done", "active", "todo", "todo"];
    case "extraction_failed":
      return ["done", "failed", "todo", "todo"];
    case "needs_review":
      return ["done", "done", "active", "todo"];
    case "approved":
      return ["done", "done", "done", "active"];
    case "completed":
      return ["done", "done", "done", "done"];
    case "action_failed":
      return ["done", "done", "done", "failed"];
    case "rejected":
      return ["done", "done", "done", "skipped"];
  }
}

export function WorkflowSteps({ status }: { status: RequestStatus }) {
  const s = states(status);
  return (
    <ol className="steps" aria-label="Workflow progress">
      {STEPS.map((label, i) => (
        <li key={label} className={`step step-${s[i]}`} aria-current={s[i] === "active" ? "step" : undefined}>
          <span className="step-marker" aria-hidden>
            {s[i] === "done" ? "✓" : s[i] === "failed" ? "!" : s[i] === "skipped" ? "–" : i + 1}
          </span>
          <span className="step-label">{label}</span>
        </li>
      ))}
    </ol>
  );
}
