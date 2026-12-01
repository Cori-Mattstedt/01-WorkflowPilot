// Mirrors backend/app/schemas.py — keep in sync.

export const REQUEST_TYPES = [
  "support_issue",
  "sales_inquiry",
  "order_change",
  "billing",
  "scheduling",
  "complaint",
  "general_question",
  "other",
] as const;
export type RequestType = (typeof REQUEST_TYPES)[number];

export const URGENCIES = ["low", "medium", "high", "critical"] as const;
export type Urgency = (typeof URGENCIES)[number];

export type RequestStatus =
  | "new"
  | "extracting"
  | "needs_review"
  | "extraction_failed"
  | "approved"
  | "completed"
  | "action_failed"
  | "rejected";

export const DATE_KINDS = ["deadline", "appointment", "other"] as const;
export type DateKind = (typeof DATE_KINDS)[number];

export interface KeyDate {
  label: string;
  date: string | null;
  kind: DateKind;
  original_text: string;
}

export interface ExtractionData {
  customer_name: string | null;
  customer_company: string | null;
  customer_email: string | null;
  request_type: RequestType;
  urgency: Urgency;
  summary: string;
  key_dates: KeyDate[];
  required_actions: string[];
  missing_details: string[];
  confidence: number;
}

/** What a reviewer approves: the extraction fields plus the task due date only a human sets. */
export interface ReviewData extends ExtractionData {
  due_date: string | null;
}

export interface RequestSummary {
  id: string;
  source: string;
  channel: string;
  sender_name: string | null;
  sender_email: string | null;
  subject: string;
  received_at: string;
  status: RequestStatus;
  /** Human-approved values once approved, else the AI suggestion; see classification_source. */
  urgency: Urgency | null;
  request_type: RequestType | null;
  classification_source: "human" | "ai" | null;
}

export interface Extraction {
  id: number;
  engine: string;
  valid: boolean;
  data: ExtractionData | null;
  /** Earliest date the AI classified as a deadline — a suggestion only. */
  suggested_due_date: string | null;
  raw_output: string | null;
  errors: string[];
  attempts: number;
  duration_ms: number;
  created_at: string;
}

export interface Review {
  id: number;
  decision: "approved" | "rejected";
  final_data: ReviewData | null;
  corrected_fields: string[];
  note: string | null;
  created_at: string;
}

export interface Action {
  id: number;
  action_type: string;
  idempotency_key: string;
  payload: Record<string, unknown>;
  status: "pending" | "succeeded" | "failed";
  attempts: number;
  external_id: string | null;
  last_error: string | null;
  updated_at: string;
}

export interface RequestDetail extends RequestSummary {
  body: string;
  extraction: Extraction | null;
  review: Review | null;
  action: Action | null;
}

/** Server-built dry run of the CRM call approval would make (POST /preview-task). */
export interface TaskPreview {
  payload: {
    title: string;
    description: string;
    customer_name: string;
    customer_company: string | null;
    customer_email: string | null;
    category: RequestType;
    priority: Urgency;
    due_date: string | null;
    checklist: string[];
    external_ref: string;
  };
  corrected_fields: string[];
  crm_mode: string;
}

export interface AuditEvent {
  id: number;
  request_id: string | null;
  event_type: string;
  actor: "user" | "ai" | "system" | "crm";
  summary: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface Health {
  status: string;
  demo_mode: boolean;
  ai: { engine: string; model: string; reachable: boolean; model_available: boolean };
  crm: { mode: string; simulated: boolean; outage: boolean };
}

export interface CrmTask {
  id: string;
  title: string;
  description: string;
  customer_name: string;
  customer_company: string | null;
  customer_email: string | null;
  category: string;
  priority: Urgency;
  due_date: string | null;
  checklist: string[];
  external_ref: string | null;
  status: string;
  created_at: string;
}
