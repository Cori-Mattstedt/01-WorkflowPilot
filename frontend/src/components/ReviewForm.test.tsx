import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ReviewForm } from "./ReviewForm";
import { ApiError } from "../api";
import { EXTRACTION, fakePreview } from "../test/fixtures";
import type { ReviewData } from "../types";

function setup(onPreview = vi.fn(async (d: ReviewData) => fakePreview(d))) {
  const onApprove = vi.fn().mockResolvedValue(undefined);
  const onReject = vi.fn().mockResolvedValue(undefined);
  const onRerun = vi.fn();
  render(
    <ReviewForm
      extraction={EXTRACTION}
      busy={false}
      onPreview={onPreview}
      onApprove={onApprove}
      onReject={onReject}
      onRerun={onRerun}
    />,
  );
  return { onApprove, onReject, onRerun, onPreview, user: userEvent.setup() };
}

describe("ReviewForm", () => {
  it("pre-fills the AI suggestion and shows engine + confidence", () => {
    setup();
    expect(screen.getByLabelText(/Customer name/)).toHaveValue("Dana Whitfield");
    expect(screen.getByLabelText(/Urgency/)).toHaveValue("critical");
    expect(screen.getByText("ollama:qwen2.5:7b-instruct")).toBeInTheDocument();
    expect(screen.getByText("92%")).toBeInTheDocument();
    expect(screen.getByText("No corrections yet")).toBeInTheDocument();
  });

  it("pre-fills the due date only from the AI deadline and lets the reviewer clear it", async () => {
    const { user, onApprove, onPreview } = setup();
    const due = screen.getByLabelText(/Task due date/);
    expect(due).toHaveValue("2026-12-04"); // the deadline, not the earlier "Issue started" date
    expect(screen.getByText(/AI suggestion: deadline “Printers needed working”/)).toBeInTheDocument();
    expect(screen.getByLabelText("Date 2 kind")).toHaveValue("other");

    await user.clear(due);
    await user.click(screen.getByRole("button", { name: /Approve & create task/ }));
    const dialog = await screen.findByRole("dialog");
    expect(onPreview.mock.calls[0][0].due_date).toBeNull();
    expect(within(dialog).getByText("None")).toBeInTheDocument();
    expect(within(dialog).getByText(/Still missing from customer/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Confirm & create task" }));
    expect(onApprove.mock.calls[0][0].due_date).toBeNull();
  });

  it("marks fields the human edited", async () => {
    const { user } = setup();
    await user.selectOptions(screen.getByLabelText(/Urgency/), "high");
    expect(screen.getByText("edited")).toBeInTheDocument();
    expect(screen.getByText("You changed: Urgency")).toBeInTheDocument();
  });

  it("does not ask the server or open the confirmation when required data is missing", async () => {
    const { user, onApprove, onPreview } = setup();
    await user.clear(screen.getByLabelText(/Customer name/));
    await user.click(screen.getByRole("button", { name: /Approve & create task/ }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByText(/Required before a CRM task can be created/)).toBeInTheDocument();
    expect(onPreview).not.toHaveBeenCalled();
    expect(onApprove).not.toHaveBeenCalled();
  });

  it("shows the server's validation error instead of opening the confirmation", async () => {
    const onPreview = vi.fn().mockRejectedValue(new ApiError("Please fix: Task due date: 2026-02-31 is not a real calendar date", 422));
    const { user, onApprove } = setup(onPreview);
    await user.click(screen.getByRole("button", { name: /Approve & create task/ }));
    expect(await screen.findByText(/did not accept this data: Please fix: Task due date/)).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(onApprove).not.toHaveBeenCalled();
  });

  it("requires explicit confirmation before approving, and can be cancelled", async () => {
    const { user, onApprove } = setup();
    await user.click(screen.getByRole("button", { name: /Approve & create task/ }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/Create task in Mock CRM/)).toBeInTheDocument();
    expect(within(dialog).getByText("Critical")).toBeInTheDocument();
    expect(onApprove).not.toHaveBeenCalled();

    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(onApprove).not.toHaveBeenCalled();
  });

  it("sends exactly the previewed, human-corrected, normalized data on confirm", async () => {
    const { user, onApprove, onPreview } = setup();
    await user.selectOptions(screen.getByLabelText(/Urgency/), "high");
    const actions = screen.getByLabelText(/Required actions/);
    await user.clear(actions);
    await user.type(actions, "Dispatch technician{Enter}{Enter}  ");
    await user.type(screen.getByLabelText(/Reviewer note/), "Checked against email");
    await user.click(screen.getByRole("button", { name: /Approve & create task/ }));
    await user.click(await screen.findByRole("button", { name: "Confirm & create task" }));

    expect(onApprove).toHaveBeenCalledTimes(1);
    const [data, note] = onApprove.mock.calls[0];
    expect(data).toEqual(onPreview.mock.calls[0][0]); // what was previewed is what is approved
    expect(data.urgency).toBe("high");
    expect(data.due_date).toBe("2026-12-04");
    expect(Object.keys(data).sort()).toEqual([
      "confidence", "customer_company", "customer_email", "customer_name", "due_date", "key_dates",
      "missing_details", "request_type", "required_actions", "summary", "urgency",
    ]);
    expect(data.required_actions).toEqual(["Dispatch technician"]);
    expect(data.customer_name).toBe("Dana Whitfield");
    expect(note).toBe("Checked against email");
  });

  it("returns keyboard focus to the Approve button after Escape, although it was disabled while loading", async () => {
    const { user } = setup(vi.fn(async (d: ReviewData) => {
      await new Promise((r) => setTimeout(r, 20)); // button shows "Preparing preview…" (disabled) meanwhile
      return fakePreview(d);
    }));
    const approve = screen.getByRole("button", { name: /Approve & create task/ });
    await user.click(approve);
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: /Approve & create task/ })).toHaveFocus());
  });

  it("requires a reason to reject", async () => {
    const { user, onReject, onApprove } = setup();
    await user.click(screen.getByRole("button", { name: /Reject/ }));
    const confirm = screen.getByRole("button", { name: "Confirm rejection" });
    expect(confirm).toBeDisabled();
    await user.type(screen.getByLabelText(/Reason for rejecting/), "Duplicate of REQ-1004");
    await user.click(confirm);
    expect(onReject).toHaveBeenCalledWith("Duplicate of REQ-1004");
    expect(onApprove).not.toHaveBeenCalled();
  });
});

/** A preview request the test resolves by hand, to edit the form while it is still pending. */
function deferredPreview() {
  const calls: { data: ReviewData; resolve: () => void }[] = [];
  const onPreview = vi.fn(
    (data: ReviewData) =>
      new Promise<ReturnType<typeof fakePreview>>((res) => {
        calls.push({ data, resolve: () => res(fakePreview(data)) });
      }),
  );
  return { onPreview, calls };
}

describe("ReviewForm preview/submission binding (R1, post-fix audit)", () => {
  it("discards a preview that was pending while the form was edited, and never submits stale data", async () => {
    const { onPreview, calls } = deferredPreview();
    const { user, onApprove } = setup(onPreview);
    const summary = screen.getByLabelText(/Summary/);

    await user.click(screen.getByRole("button", { name: /Approve & create task/ }));
    expect(onPreview).toHaveBeenCalledTimes(1); // preview for the ORIGINAL summary is now pending

    await user.clear(summary);
    await user.type(summary, "Changed while preview was loading.");
    await act(async () => calls[0].resolve());

    // The stale preview must not open a confirmation for data the form no longer contains.
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(await screen.findByText(/form changed while the preview was being prepared/)).toBeInTheDocument();
    expect(onApprove).not.toHaveBeenCalled();

    // Approving again previews and submits the edited data — and both match.
    await user.click(screen.getByRole("button", { name: /Approve & create task/ }));
    await act(async () => calls[1].resolve());
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getAllByText("Changed while preview was loading.").length).toBeGreaterThan(0);
    await user.click(within(dialog).getByRole("button", { name: "Confirm & create task" }));
    expect(onApprove).toHaveBeenCalledTimes(1);
    expect(onApprove.mock.calls[0][0].summary).toBe("Changed while preview was loading.");
    expect(onApprove.mock.calls[0][0]).toEqual(calls[1].data);
  });

  it("submits exactly the snapshot shown in the preview", async () => {
    const { onPreview, calls } = deferredPreview();
    const { user, onApprove } = setup(onPreview);
    await user.selectOptions(screen.getByLabelText(/Urgency/), "high");
    await user.type(screen.getByLabelText(/Reviewer note/), "Checked");

    await user.click(screen.getByRole("button", { name: /Approve & create task/ }));
    await act(async () => calls[0].resolve());
    const dialog = await screen.findByRole("dialog");
    const shownTitle = within(dialog).getByText("Title").nextElementSibling?.textContent;
    const shownPriority = within(dialog).getByText("Priority").nextElementSibling?.textContent;
    await user.click(within(dialog).getByRole("button", { name: "Confirm & create task" }));

    const [submitted, note] = onApprove.mock.calls[0];
    expect(submitted).toEqual(calls[0].data); // same data the server previewed
    expect(shownTitle).toBe(submitted.summary);
    expect(shownPriority).toBe("High");
    expect(submitted.urgency).toBe("high");
    expect(note).toBe("Checked");
  });

  it("freezes the previewed snapshot, so nothing can change what is sent after preview", async () => {
    const { onPreview, calls } = deferredPreview();
    const { user, onApprove } = setup(onPreview);
    await user.click(screen.getByRole("button", { name: /Approve & create task/ }));
    const sent = calls[0].data;
    expect(Object.isFrozen(sent)).toBe(true);
    expect(Object.isFrozen(sent.key_dates[0])).toBe(true);
    expect(() => {
      (sent as { summary: string }).summary = "mutated";
    }).toThrow(TypeError);

    await act(async () => calls[0].resolve());
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Confirm & create task" }));
    expect(onApprove.mock.calls[0][0]).toBe(sent); // the very object the server previewed
    expect(onApprove.mock.calls[0][0].summary).toBe("All three front-desk printers are offline.");
  });
});
