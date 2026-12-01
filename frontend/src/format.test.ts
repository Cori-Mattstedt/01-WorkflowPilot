import { describeError } from "./api";
import { changedFields, toReviewData } from "./format";
import { AI_DATA, REVIEW_DATA } from "./test/fixtures";

describe("changedFields", () => {
  it("is empty when nothing changed", () => {
    expect(changedFields(REVIEW_DATA, structuredClone(REVIEW_DATA))).toEqual([]);
  });

  it("lists edited fields and ignores confidence", () => {
    const edited = { ...REVIEW_DATA, urgency: "high" as const, required_actions: ["Dispatch tech"], confidence: 0.1 };
    expect(changedFields(REVIEW_DATA, edited)).toEqual(["urgency", "required_actions"]);
  });

  it("counts a changed due date as a correction", () => {
    expect(changedFields(REVIEW_DATA, { ...REVIEW_DATA, due_date: null })).toEqual(["due_date"]);
  });
});

describe("toReviewData", () => {
  it("starts the review due date from the AI deadline suggestion only", () => {
    expect(toReviewData(AI_DATA, "2026-12-04").due_date).toBe("2026-12-04");
    expect(toReviewData(AI_DATA, null).due_date).toBeNull();
  });

  it("does not mutate the AI suggestion", () => {
    const review = toReviewData(AI_DATA, null);
    review.key_dates[0].label = "changed";
    expect(AI_DATA.key_dates[0].label).not.toBe("changed");
  });
});

describe("describeError", () => {
  it("passes through string details", () => {
    expect(describeError(409, { detail: "Request is 'completed' and cannot be approved" })).toMatch(/cannot be approved/);
  });

  it("formats FastAPI 422 validation lists with readable field names", () => {
    const body = {
      detail: [
        { loc: ["body", "data", "customer_name"], msg: "Input should be a valid string" },
        { loc: ["body", "data", "due_date"], msg: "Value error, 2026-02-31 is not a real calendar date" },
        { loc: ["body", "data", "key_dates", 1, "label"], msg: "String should have at least 1 character" },
      ],
    };
    expect(describeError(422, body)).toBe(
      "Please fix: Customer name: Input should be a valid string; " +
        "Task due date: 2026-02-31 is not a real calendar date; " +
        "Key dates #2 label: String should have at least 1 character",
    );
  });

  it("explains server errors instead of showing a bare status", () => {
    expect(describeError(500, "Internal Server Error")).toMatch(/unexpected error \(HTTP 500\)/);
    expect(describeError(404, null)).toBe("Request failed (HTTP 404)");
  });
});
