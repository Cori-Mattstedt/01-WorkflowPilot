import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { POLL_MS, RequestDetail } from "./RequestDetail";
import { api } from "../api";
import { AI_DATA, EXTRACTION, REVIEW_DATA, fakePreview, makeDetail } from "../test/fixtures";

vi.mock("../api", async (orig) => {
  const actual = await orig<typeof import("../api")>();
  return {
    ...actual,
    api: {
      getRequest: vi.fn(),
      audit: vi.fn(),
      extract: vi.fn(),
      approve: vi.fn(),
      previewTask: vi.fn(),
      reject: vi.fn(),
      retryAction: vi.fn(),
    },
  };
});

const mocked = vi.mocked(api);

beforeEach(() => {
  vi.resetAllMocks();
  mocked.audit.mockResolvedValue([]);
  mocked.previewTask.mockImplementation(async (_id, data) => fakePreview(data));
});

afterEach(() => {
  vi.useRealTimers();
});

function renderDetail() {
  const onChanged = vi.fn();
  render(<RequestDetail requestId="REQ-1001" aiEngine="ollama:qwen2.5:7b-instruct" onChanged={onChanged} />);
  return { onChanged, user: userEvent.setup() };
}

describe("RequestDetail workflow", () => {
  it("runs extraction, then approval, and shows the created CRM task", async () => {
    mocked.getRequest.mockResolvedValue(makeDetail());
    mocked.extract.mockResolvedValue(
      makeDetail({
        status: "needs_review",
        extraction: EXTRACTION,
        urgency: "critical",
        request_type: "support_issue",
        classification_source: "ai",
      }),
    );
    mocked.approve.mockResolvedValue(
      makeDetail({
        status: "completed",
        extraction: EXTRACTION,
        urgency: "high",
        request_type: "support_issue",
        classification_source: "human",
        review: { id: 1, decision: "approved", final_data: REVIEW_DATA, corrected_fields: [], note: null, created_at: "" },
        action: {
          id: 1,
          action_type: "crm.create_task",
          idempotency_key: "wp-REQ-1001-review-1",
          payload: { title: AI_DATA.summary },
          status: "succeeded",
          attempts: 1,
          external_id: "TCK-5001",
          last_error: null,
          updated_at: "",
        },
      }),
    );
    const { user, onChanged } = renderDetail();

    await user.click(await screen.findByRole("button", { name: "Run AI extraction" }));
    expect(mocked.extract).toHaveBeenCalledWith("REQ-1001");
    expect(await screen.findByLabelText(/Customer name/)).toHaveValue("Dana Whitfield");
    expect(screen.getByText("AI suggestion")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Approve & create task/ }));
    expect(mocked.approve).not.toHaveBeenCalled(); // confirmation dialog first
    await user.click(await screen.findByRole("button", { name: "Confirm & create task" }));
    expect(mocked.previewTask).toHaveBeenCalledWith("REQ-1001", expect.objectContaining({ due_date: "2026-12-04" }));

    expect(await screen.findByText("CRM task TCK-5001 created")).toBeInTheDocument();
    expect(mocked.approve).toHaveBeenCalledWith("REQ-1001", expect.objectContaining({ customer_name: "Dana Whitfield" }), "");
    expect(screen.getByText(/AI suggestion approved as-is/)).toBeInTheDocument();
    expect(screen.getByText("Human-approved")).toBeInTheDocument();
    expect(screen.getByText("High")).toBeInTheDocument(); // header shows the human-approved urgency
    expect(onChanged).toHaveBeenCalled();
  });

  it("shows validation errors and raw output when extraction fails", async () => {
    mocked.getRequest.mockResolvedValue(
      makeDetail({
        status: "extraction_failed",
        extraction: { ...EXTRACTION, valid: false, data: null, attempts: 2, errors: ["urgency: Input should be 'low', 'medium', 'high' or 'critical'"], raw_output: "{bad" },
      }),
    );
    renderDetail();
    expect(await screen.findByText(/AI extraction failed — nothing was sent anywhere/)).toBeInTheDocument();
    expect(screen.getByText(/urgency: Input should be/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry extraction" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: /Approve/ })).not.toBeInTheDocument();
  });

  it("offers a safe retry when the CRM call failed", async () => {
    const failed = makeDetail({
      status: "action_failed",
      extraction: EXTRACTION,
      action: {
        id: 1,
        action_type: "crm.create_task",
        idempotency_key: "wp-REQ-1001-review-1",
        payload: { title: "t" },
        status: "failed",
        attempts: 1,
        external_id: null,
        last_error: "CRM returned HTTP 503: Mock CRM is in simulated outage mode",
        updated_at: "",
      },
    });
    mocked.getRequest.mockResolvedValue(failed);
    mocked.retryAction.mockResolvedValue({ ...failed, status: "completed", action: { ...failed.action!, status: "succeeded", attempts: 2, external_id: "TCK-5001", last_error: null } });
    const { user } = renderDetail();

    expect(await screen.findByText(/HTTP 503/)).toBeInTheDocument();
    expect(screen.getAllByText("wp-REQ-1001-review-1").length).toBeGreaterThan(0);
    await user.click(screen.getByRole("button", { name: "Retry CRM action" }));
    expect(await screen.findByText("CRM task TCK-5001 created")).toBeInTheDocument();
  });

  it("surfaces API errors without changing state", async () => {
    mocked.getRequest.mockResolvedValue(makeDetail());
    mocked.extract.mockRejectedValue(new Error("Request is 'extracting' and cannot run"));
    const { user } = renderDetail();
    await user.click(await screen.findByRole("button", { name: "Run AI extraction" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("cannot run");
    expect(screen.getByRole("button", { name: "Run AI extraction" })).toBeEnabled();
  });
  it("keeps polling a request that is still extracting on the server (e.g. after a page reload)", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    mocked.getRequest
      .mockResolvedValueOnce(makeDetail({ status: "extracting" }))
      .mockResolvedValueOnce(makeDetail({ status: "extracting" }))
      .mockResolvedValue(makeDetail({ status: "needs_review", extraction: EXTRACTION, classification_source: "ai" }));
    const { onChanged } = renderDetail();

    const button = await screen.findByRole("button", { name: "Extraction in progress…" });
    expect(button).toBeDisabled(); // cannot start a second extraction (the server would answer 409)

    await act(() => vi.advanceTimersByTimeAsync(POLL_MS + 50));
    await act(() => vi.advanceTimersByTimeAsync(POLL_MS + 50));
    expect(await screen.findByLabelText(/Customer name/)).toHaveValue("Dana Whitfield");
    expect(onChanged).toHaveBeenCalled();
    const calls = mocked.getRequest.mock.calls.length;
    await act(() => vi.advanceTimersByTimeAsync(POLL_MS * 3));
    expect(mocked.getRequest.mock.calls.length).toBe(calls); // stops polling once settled
  });

  it("does not poll a settled request", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    mocked.getRequest.mockResolvedValue(makeDetail());
    renderDetail();
    await screen.findByRole("button", { name: "Run AI extraction" });
    await act(() => vi.advanceTimersByTimeAsync(POLL_MS * 3));
    expect(mocked.getRequest).toHaveBeenCalledTimes(1);
  });

  it("shows a retry that is still running instead of offering another retry", async () => {
    mocked.getRequest.mockResolvedValue(
      makeDetail({
        status: "action_failed",
        extraction: EXTRACTION,
        action: {
          id: 1,
          action_type: "crm.create_task",
          idempotency_key: "wp-REQ-1001-review-1",
          payload: { title: "t" },
          status: "pending",
          attempts: 2,
          external_id: null,
          last_error: "CRM returned HTTP 503 (error): down",
          updated_at: "",
        },
      }),
    );
    renderDetail();
    expect(await screen.findByText("Retrying CRM call…")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retry CRM action" })).not.toBeInTheDocument();
  });
});
