import { FIELD_LABEL } from "./format";
import type { AuditEvent, CrmTask, Health, RequestDetail, RequestSummary, ReviewData, TaskPreview } from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** "key_dates.1.label" → "Key dates #2 label"; "due_date" → "Task due date". */
function fieldName(loc: (string | number)[]): string {
  const parts = loc.filter((p) => p !== "body" && p !== "data");
  return parts
    .map((p, i) => (typeof p === "number" ? `#${p + 1}` : i === 0 ? (FIELD_LABEL[p] ?? p) : p.replace(/_/g, " ")))
    .join(" ");
}

/** Turn FastAPI error bodies (string detail or 422 validation list) into readable text. */
export function describeError(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const msgs = detail.map((d: { loc?: (string | number)[]; msg?: string }) => {
      const msg = String(d.msg ?? "is invalid").replace(/^Value error, /, "");
      const field = fieldName(d.loc ?? []);
      return field ? `${field}: ${msg}` : msg;
    });
    return `Please fix: ${msgs.join("; ")}`;
  }
  if (status >= 500) return `The backend hit an unexpected error (HTTP ${status}). Check the backend console, then try again.`;
  return `Request failed (HTTP ${status})`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError("Cannot reach the WorkflowPilot backend. Is it running on port 8089?", 0);
  }
  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  if (!res.ok) throw new ApiError(describeError(res.status, body), res.status);
  return body as T;
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  health: () => request<Health>("/api/health"),
  listRequests: () => request<RequestSummary[]>("/api/requests"),
  getRequest: (id: string) => request<RequestDetail>(`/api/requests/${encodeURIComponent(id)}`),
  extract: (id: string) => post<RequestDetail>(`/api/requests/${encodeURIComponent(id)}/extract`),
  previewTask: (id: string, data: ReviewData) =>
    post<TaskPreview>(`/api/requests/${encodeURIComponent(id)}/preview-task`, { data }),
  approve: (id: string, data: ReviewData, note: string) =>
    post<RequestDetail>(`/api/requests/${encodeURIComponent(id)}/approve`, { data, note: note || null, confirm: true }),
  reject: (id: string, reason: string) =>
    post<RequestDetail>(`/api/requests/${encodeURIComponent(id)}/reject`, { reason }),
  retryAction: (id: string) => post<RequestDetail>(`/api/requests/${encodeURIComponent(id)}/retry-action`),
  audit: (requestId?: string) =>
    request<AuditEvent[]>(`/api/audit${requestId ? `?request_id=${encodeURIComponent(requestId)}` : ""}`),
  resetDemo: () => post<{ reset: boolean; sample_requests: number }>("/api/demo/reset"),
  crmTasks: () => request<CrmTask[]>("/mock-crm/api/v1/tasks"),
  setCrmOutage: (outage: boolean) =>
    request<{ outage: boolean }>("/mock-crm/api/v1/_simulate", { method: "PUT", body: JSON.stringify({ outage }) }),
};
