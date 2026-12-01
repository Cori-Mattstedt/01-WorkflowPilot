import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AuditView } from "./AuditView";
import { api } from "../api";

vi.mock("../api", async (orig) => {
  const actual = await orig<typeof import("../api")>();
  return { ...actual, api: { audit: vi.fn() } };
});

beforeEach(() => {
  vi.mocked(api.audit).mockResolvedValue([
    {
      id: 7,
      request_id: "REQ-1001",
      event_type: "review.approved",
      actor: "user",
      summary: "Human explicitly confirmed CRM task creation (no corrections)",
      details: { confirmed: true, idempotency_key: "wp-REQ-1001-review-1" },
      created_at: "2026-11-30T13:00:00+00:00",
    },
  ]);
});

describe("AuditView", () => {
  it("expands event details from the keyboard", async () => {
    const user = userEvent.setup();
    render(<AuditView onOpenRequest={vi.fn()} />);
    const toggle = await screen.findByRole("button", { name: /review\.approved/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    toggle.focus();
    await user.keyboard("{Enter}");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText(/"confirmed": true/)).toBeInTheDocument();

    await user.keyboard("{Enter}");
    expect(screen.queryByText(/"confirmed": true/)).not.toBeInTheDocument();
  });
});
