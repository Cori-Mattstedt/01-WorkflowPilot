import type { Extraction, ExtractionData, RequestDetail, ReviewData, TaskPreview } from "../types";

export const AI_DATA: ExtractionData = {
  customer_name: "Dana Whitfield",
  customer_company: "Maple Ridge Dental",
  customer_email: "dana.whitfield@mapleridgedental.example",
  request_type: "support_issue",
  urgency: "critical",
  summary: "All three front-desk printers are offline.",
  key_dates: [
    { label: "Printers needed working", date: "2026-12-04", kind: "deadline", original_text: "by Friday" },
    { label: "Issue started", date: "2026-11-30", kind: "other", original_text: "this morning" },
  ],
  required_actions: ["Remote in to diagnose", "Call Dana"],
  missing_details: ["Printer models"],
  confidence: 0.92,
};

export const EXTRACTION: Extraction & { data: ExtractionData } = {
  id: 1,
  engine: "ollama:qwen2.5:7b-instruct",
  valid: true,
  data: AI_DATA,
  suggested_due_date: "2026-12-04",
  raw_output: "{}",
  errors: [],
  attempts: 1,
  duration_ms: 3100,
  created_at: "2026-11-30T13:00:00+00:00",
};

export const REVIEW_DATA: ReviewData = { ...AI_DATA, due_date: "2026-12-04" };

export function makeDetail(overrides: Partial<RequestDetail> = {}): RequestDetail {
  return {
    id: "REQ-1001",
    source: "sample",
    channel: "email",
    sender_name: "Dana Whitfield",
    sender_email: "dana.whitfield@mapleridgedental.example",
    subject: "URGENT - all printers offline at front desk",
    received_at: "2026-11-30T08:12:00-05:00",
    status: "new",
    urgency: null,
    request_type: null,
    classification_source: null,
    body: "None of the three printers will print.",
    extraction: null,
    review: null,
    action: null,
    ...overrides,
  };
}

/** Stand-in for the server's POST /preview-task response (the real one is tested in pytest). */
export function fakePreview(data: ReviewData, corrected: string[] = []): TaskPreview {
  const missing = data.missing_details.length
    ? `\n\nStill missing from customer:\n${data.missing_details.map((m) => `- ${m}`).join("\n")}`
    : "";
  return {
    payload: {
      title: data.summary,
      description: `${data.summary}${missing}\n\nSource: WorkflowPilot request REQ-1001 (human-approved AI extraction).`,
      customer_name: data.customer_name ?? "",
      customer_company: data.customer_company,
      customer_email: data.customer_email,
      category: data.request_type,
      priority: data.urgency,
      due_date: data.due_date,
      checklist: data.required_actions,
      external_ref: "REQ-1001",
    },
    corrected_fields: corrected,
    crm_mode: "mock-in-process",
  };
}
