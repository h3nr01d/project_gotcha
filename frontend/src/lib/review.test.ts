import { describe, expect, it } from "vitest";

import type { Me, ReasonCodes } from "@/lib/api-types";

import {
  NOTE_MAX,
  allowedActions,
  formatWhen,
  noActionsReason,
  noteProblem,
  reasonLabel,
  reasonProblem,
  reasonsFor,
  reviewerLabel,
} from "./review";

const auditor: Me = { id: "a-1", roles: ["auditor"], review_actions: { OPEN: ["ESCALATED", "CLEARED", "CONFIRMED_GHOST"] } };
const approver: Me = {
  id: "p-1",
  roles: ["approver"],
  review_actions: {
    OPEN: ["CLEARED", "CONFIRMED_GHOST", "ESCALATED"],
    ESCALATED: ["CLEARED", "CONFIRMED_GHOST", "OPEN"],
    CLEARED: ["OPEN"],
    CONFIRMED_GHOST: ["OPEN"],
  },
};
const admin: Me = { id: "d-1", roles: ["admin"], review_actions: {} };

describe("allowedActions", () => {
  it("lists the server's actions in a fixed order", () => {
    expect(allowedActions(auditor, "OPEN")).toEqual(["CLEARED", "CONFIRMED_GHOST", "ESCALATED"]);
  });
  it("is empty for a status the role cannot change", () => {
    expect(allowedActions(auditor, "ESCALATED")).toEqual([]);
    expect(allowedActions(admin, "OPEN")).toEqual([]);
  });
  it("is empty while the user is unknown", () => expect(allowedActions(undefined, "OPEN")).toEqual([]));
  it("never offers the current status", () => {
    expect(allowedActions({ ...approver, review_actions: { CLEARED: ["CLEARED", "OPEN"] } }, "CLEARED")).toEqual(["OPEN"]);
  });
});

describe("noActionsReason", () => {
  it("explains a role that cannot review", () => expect(noActionsReason(admin, "OPEN")).toMatch(/cannot|not review/));
  it("says an escalated case waits for an approver", () =>
    expect(noActionsReason(auditor, "ESCALATED")).toBe("This case is waiting for an approver."));
  it("says only an approver can reopen", () => expect(noActionsReason(auditor, "CLEARED")).toMatch(/approver can reopen/));
});

describe("noteProblem", () => {
  it.each(["", "   ", "\n\t"])("needs text (%j)", (n) => expect(noteProblem(n)).toMatch(/Write a note/));
  it("accepts a note at the limit after trimming", () => expect(noteProblem(` ${"a".repeat(NOTE_MAX)} `)).toBeNull());
  it("refuses a note over the limit", () => expect(noteProblem("a".repeat(NOTE_MAX + 1))).toMatch(/under 2,000/));
});

describe("reviewerLabel", () => {
  it("says You for the signed-in user", () => expect(reviewerLabel("a-1", "a-1")).toBe("You"));
  it("shortens other ids", () =>
    expect(reviewerLabel("1a2b3c4d-0000-0000-0000-000000000000", "x")).toBe("User 1a2b3c4d"));
  it("handles a missing id", () => expect(reviewerLabel(null)).toBe("Unknown reviewer"));
});

describe("formatWhen", () => {
  it("formats in the given zone", () => expect(formatWhen("2026-12-20T14:05:00Z", "UTC")).toBe("20 Dec 2026, 14:05"));
  it("shows a dash for null and the raw value for junk", () => {
    expect(formatWhen(null)).toBe("—");
    expect(formatWhen("not a date")).toBe("not a date");
  });
});

describe("reason codes (PRO-53)", () => {
  const codes: ReasonCodes["statuses"] = {
    CLEARED: [{ code: "VERIFIED_IN_PERSON", label: "Verified in person" }],
    ESCALATED: [{ code: "NEEDS_HR_CONFIRMATION", label: "Needs HR confirmation" }],
  };

  it("lists a decision's reasons, and none for a reopen or before loading", () => {
    expect(reasonsFor(codes, "CLEARED").map((r) => r.code)).toEqual(["VERIFIED_IN_PERSON"]);
    expect(reasonsFor(codes, "OPEN")).toEqual([]);
    expect(reasonsFor(undefined, "CLEARED")).toEqual([]);
  });

  it("requires one of the listed reasons when there are any", () => {
    const cleared = reasonsFor(codes, "CLEARED");
    expect(reasonProblem(cleared, "")).toBe("Choose a reason for the decision.");
    expect(reasonProblem(cleared, "NEEDS_HR_CONFIRMATION")).toBe("Choose one of the listed reasons.");
    expect(reasonProblem(cleared, "VERIFIED_IN_PERSON")).toBeNull();
    expect(reasonProblem([], "")).toBeNull();
  });

  it("labels a stored code, and shows an unknown code as itself", () => {
    expect(reasonLabel(codes, "NEEDS_HR_CONFIRMATION")).toBe("Needs HR confirmation");
    expect(reasonLabel(codes, "RETIRED_CODE")).toBe("RETIRED_CODE");
    expect(reasonLabel(undefined, "VERIFIED_IN_PERSON")).toBe("VERIFIED_IN_PERSON");
    expect(reasonLabel(codes, null)).toBeNull();
  });
});
