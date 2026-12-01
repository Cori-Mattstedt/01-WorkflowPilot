import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "./App";
import { ApiError, api } from "./api";
import type { Health, RequestSummary } from "./types";

vi.mock("./api", async (orig) => {
  const actual = await orig<typeof import("./api")>();
  return {
    ...actual,
    api: { listRequests: vi.fn(), health: vi.fn(), resetDemo: vi.fn(), audit: vi.fn(), crmTasks: vi.fn() },
  };
});

const mocked = vi.mocked(api);

const HEALTH: Health = {
  status: "ok",
  demo_mode: true,
  ai: { engine: "ollama:qwen2.5:7b-instruct", model: "qwen2.5:7b-instruct", reachable: true, model_available: true },
  crm: { mode: "mock-in-process", simulated: true, outage: false },
};

const REQ: RequestSummary = {
  id: "REQ-1001",
  source: "sample",
  channel: "email",
  sender_name: "Dana Whitfield",
  sender_email: "dana.whitfield@mapleridgedental.example",
  subject: "URGENT - all printers offline",
  received_at: "2026-11-30T08:12:00-05:00",
  status: "completed",
  urgency: "high",
  request_type: "support_issue",
  classification_source: "human",
};

beforeEach(() => {
  vi.resetAllMocks();
  mocked.listRequests.mockResolvedValue([REQ]);
  mocked.health.mockResolvedValue(HEALTH);
  mocked.audit.mockResolvedValue([]);
  mocked.crmTasks.mockResolvedValue([]);
});

describe("App shell", () => {
  it("has a labelled main navigation that marks the current page", async () => {
    const user = userEvent.setup();
    render(<App />);
    const nav = screen.getByRole("navigation", { name: "Main navigation" });
    expect(within(nav).getByRole("button", { name: /Inbox/ })).toHaveAttribute("aria-current", "page");
    await user.click(within(nav).getByRole("button", { name: "Audit log" }));
    expect(within(nav).getByRole("button", { name: "Audit log" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("button", { name: /Inbox/ })).not.toHaveAttribute("aria-current");
  });

  it("shows the human-approved urgency in the inbox list", async () => {
    render(<App />);
    expect(await screen.findByText("High")).toBeInTheDocument();
  });

  it("reports a failed demo reset instead of failing silently", async () => {
    const user = userEvent.setup();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    mocked.resetDemo.mockRejectedValue(new ApiError("Cannot reset while work is in progress (REQ-1003).", 409));
    render(<App />);
    await user.click(screen.getByRole("button", { name: "Reset demo data" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Demo reset failed: Cannot reset while work is in progress (REQ-1003).",
    );
    expect(screen.getByRole("button", { name: "Reset demo data" })).toBeEnabled();
  });

  it("does nothing when the reset is not confirmed", async () => {
    const user = userEvent.setup();
    vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<App />);
    await user.click(screen.getByRole("button", { name: "Reset demo data" }));
    expect(mocked.resetDemo).not.toHaveBeenCalled();
  });
});
