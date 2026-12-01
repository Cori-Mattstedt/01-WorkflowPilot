import type { DateKind, ExtractionData, RequestStatus, RequestType, ReviewData, Urgency } from "./types";

export const STATUS_LABEL: Record<RequestStatus, string> = {
  new: "New",
  extracting: "Extracting",
  needs_review: "Needs review",
  extraction_failed: "Extraction failed",
  approved: "Approved",
  completed: "Completed",
  action_failed: "Action failed",
  rejected: "Rejected",
};

export const TYPE_LABEL: Record<RequestType, string> = {
  support_issue: "Support issue",
  sales_inquiry: "Sales inquiry",
  order_change: "Order change",
  billing: "Billing",
  scheduling: "Scheduling",
  complaint: "Complaint",
  general_question: "General question",
  other: "Other",
};

export const URGENCY_LABEL: Record<Urgency, string> = {
  low: "Low",
  medium: "Medium",
  high: "High",
  critical: "Critical",
};

export const FIELD_LABEL: Record<string, string> = {
  customer_name: "Customer name",
  customer_company: "Company",
  customer_email: "Email",
  request_type: "Request type",
  urgency: "Urgency",
  summary: "Summary",
  key_dates: "Key dates",
  required_actions: "Required actions",
  missing_details: "Missing details",
  due_date: "Task due date",
};

export const DATE_KIND_LABEL: Record<DateKind, string> = {
  deadline: "Deadline",
  appointment: "Appointment",
  other: "Other / reference",
};

export function formatDateTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export function formatDate(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" });
}

/** Field names whose value differs between the AI suggestion and the human-edited version. */
export function changedFields(ai: ReviewData | null, edited: ReviewData): string[] {
  if (!ai) return [];
  return Object.keys(FIELD_LABEL).filter(
    (k) => JSON.stringify(ai[k as keyof ReviewData]) !== JSON.stringify(edited[k as keyof ReviewData]),
  );
}

/** The AI suggestion as review data: the due date starts as the AI's deadline suggestion. */
export function toReviewData(data: ExtractionData, suggestedDueDate: string | null): ReviewData {
  return { ...structuredClone(data), due_date: suggestedDueDate };
}
