// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Me } from "@/lib/api-types";
import { employee } from "@/test/fixtures";

const getMe = vi.fn();
const listReviews = vi.fn();
const reviewEmployee = vi.fn();
vi.mock("@/lib/api", async (orig) => ({
  ...(await orig<typeof import("@/lib/api")>()),
  api: {
    getMe: (...a: unknown[]) => getMe(...a),
    listReviews: (...a: unknown[]) => listReviews(...a),
    reviewEmployee: (...a: unknown[]) => reviewEmployee(...a),
  },
}));

import { ApiError } from "@/lib/api";

import { ReviewPanel } from "./review-panel";

const AUDITOR: Me = { id: "a-1", roles: ["auditor"], review_actions: { OPEN: ["CLEARED", "CONFIRMED_GHOST", "ESCALATED"] } };
const APPROVER: Me = {
  id: "p-1",
  roles: ["approver"],
  review_actions: {
    OPEN: ["CLEARED", "CONFIRMED_GHOST", "ESCALATED"],
    ESCALATED: ["CLEARED", "CONFIRMED_GHOST", "OPEN"],
    CLEARED: ["OPEN"],
    CONFIRMED_GHOST: ["OPEN"],
  },
};
const ADMIN: Me = { id: "d-1", roles: ["admin"], review_actions: {} };

const onSaved = vi.fn();
const onReload = vi.fn();

async function show(e = employee(), me: Me = AUDITOR) {
  getMe.mockResolvedValue(me);
  await act(async () => {
    render(<ReviewPanel employee={e} onSaved={onSaved} onReload={onReload} />);
  });
}

async function decide(action: string, note: string) {
  fireEvent.click(screen.getByRole("button", { name: action }));
  fireEvent.change(screen.getByLabelText("Note (required)"), { target: { value: note } });
  const save = screen.getAllByRole("button").find((b) => b.textContent?.startsWith("Save"))!;
  await act(async () => fireEvent.click(save));
}

beforeEach(() => listReviews.mockResolvedValue([]));

afterEach(() => {
  cleanup();
  for (const m of [getMe, listReviews, reviewEmployee, onSaved, onReload]) m.mockReset();
});

describe("ReviewPanel actions", () => {
  it("offers an auditor clear, confirm and escalate on an open case", async () => {
    await show();
    const group = screen.getByRole("group", { name: "Review decision" });
    expect(within(group).getAllByRole("button").map((b) => b.textContent)).toEqual([
      "Clear",
      "Confirm ghost",
      "Escalate to approver",
    ]);
  });

  it("hides every button from a user without a reviewer role (BR-003)", async () => {
    await show(employee(), ADMIN);
    expect(screen.queryByRole("group", { name: "Review decision" })).toBeNull();
    expect(screen.getByText(/can view cases but not review them/)).toBeTruthy();
  });

  it("tells an auditor an escalated case waits for an approver", async () => {
    await show(employee({ review_status: "ESCALATED" }));
    expect(screen.queryByRole("group", { name: "Review decision" })).toBeNull();
    expect(screen.getByText("This case is waiting for an approver.")).toBeTruthy();
  });

  it("lets an approver resolve an escalation or reopen it", async () => {
    await show(employee({ review_status: "ESCALATED" }), APPROVER);
    const group = screen.getByRole("group", { name: "Review decision" });
    expect(within(group).getAllByRole("button").map((b) => b.textContent)).toEqual(["Clear", "Confirm ghost", "Reopen"]);
  });

  it("shows no buttons until the user's permissions are known", async () => {
    getMe.mockReturnValue(new Promise(() => {}));
    await act(async () => {
      render(<ReviewPanel employee={employee()} onSaved={onSaved} onReload={onReload} />);
    });
    expect(screen.queryByRole("button", { name: "Clear" })).toBeNull();
    expect(screen.getByText("Checking what you can do…")).toBeTruthy();
  });

  it("shows the error and a retry if permissions cannot be read", async () => {
    getMe.mockRejectedValueOnce(new ApiError(503, "Role lookup unavailable", "r-1")).mockResolvedValue(AUDITOR);
    await act(async () => {
      render(<ReviewPanel employee={employee()} onSaved={onSaved} onReload={onReload} />);
    });
    expect(screen.getByRole("alert").textContent).toMatch(/reference r-1/);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Try again" })));
    expect(screen.getByRole("button", { name: "Clear" })).toBeTruthy();
  });
});

describe("ReviewPanel saving", () => {
  it("sends the decision once with the status the reviewer saw and a trimmed note", async () => {
    const saved = employee({ review_status: "CLEARED", review_note: "Matched HR file", reviewed_by: "a-1", reviewed_at: "2026-12-20T10:00:00Z" });
    reviewEmployee.mockResolvedValue(saved);
    await show();
    await decide("Clear", "  Matched HR file  ");
    expect(reviewEmployee).toHaveBeenCalledTimes(1);
    expect(reviewEmployee).toHaveBeenCalledWith("emp-1", { status: "CLEARED", expected_status: "OPEN", note: "Matched HR file" });
    expect(onSaved).toHaveBeenCalledWith(saved);
    expect(listReviews).toHaveBeenCalledTimes(2);
  });

  it("explains what each decision means for the payee list", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.getByText(/becomes Approved on the payee list/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Clear" }).getAttribute("aria-pressed")).toBe("true");
  });

  it("requires a note and sends nothing without one (FR-024)", async () => {
    await show();
    await decide("Confirm ghost", "   ");
    expect(reviewEmployee).not.toHaveBeenCalled();
    expect(screen.getByText("Write a note explaining the decision.")).toBeTruthy();
    expect(screen.getByLabelText("Note (required)").getAttribute("aria-invalid")).toBe("true");
  });

  it("does not send twice while a save is in flight", async () => {
    let resolve!: (v: unknown) => void;
    reviewEmployee.mockReturnValue(new Promise((r) => (resolve = r)));
    await show();
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    fireEvent.change(screen.getByLabelText("Note (required)"), { target: { value: "ok" } });
    const form = screen.getByLabelText("Note (required)").closest("form")!;
    await act(async () => {
      fireEvent.submit(form);
      fireEvent.submit(form);
    });
    expect(reviewEmployee).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Saving…" })).toBeTruthy();
    await act(async () => resolve(employee({ review_status: "CLEARED" })));
  });

  it("on 409 keeps nothing and offers to reload the case", async () => {
    reviewEmployee.mockRejectedValue(new ApiError(409, "The case changed since you opened it", "c-1"));
    await show();
    await decide("Escalate to approver", "Needs an approver");
    expect(screen.getByRole("alert").textContent).toMatch(/changed after you opened it/);
    expect(onSaved).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Reload case" }));
    expect(onReload).toHaveBeenCalledTimes(1);
  });

  it("shows the server's reason on 403", async () => {
    reviewEmployee.mockRejectedValue(new ApiError(403, "Only an approver can change a case from ESCALATED to CLEARED", "f-1"));
    await show();
    await decide("Clear", "ok");
    expect(screen.getByRole("alert").textContent).toBe(
      "Only an approver can change a case from ESCALATED to CLEARED (reference f-1)",
    );
  });

  it("shows a rejected note's reason on 422", async () => {
    reviewEmployee.mockRejectedValue(
      new ApiError(422, "Some fields are invalid.", "v-1", [{ loc: ["body", "note"], msg: "a note is required", type: "value_error" }]),
    );
    await show();
    await decide("Clear", "x");
    expect(screen.getByRole("alert").textContent).toBe("The note was not accepted: a note is required.");
  });

  it("cancel closes the form without sending", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByLabelText("Note (required)")).toBeNull();
    expect(reviewEmployee).not.toHaveBeenCalled();
  });
});

describe("ReviewPanel decision and history", () => {
  it("says a case has not been reviewed yet", async () => {
    await show();
    expect(screen.getByText(/Not reviewed yet/)).toBeTruthy();
    expect(screen.getByText("No review decisions yet.")).toBeTruthy();
  });

  it("shows the saved state, reviewer and time", async () => {
    await show(
      employee({ review_status: "CONFIRMED_GHOST", review_note: "No HR record", reviewed_by: "a-1", reviewed_at: "2026-12-20T10:00:00Z" }),
    );
    expect(screen.getByText("You")).toBeTruthy();
    expect(screen.getByText("No HR record")).toBeTruthy();
    expect(document.querySelector("time")?.getAttribute("dateTime")).toBe("2026-12-20T10:00:00Z");
  });

  it("lists every decision from the audit log, oldest first", async () => {
    listReviews.mockResolvedValue([
      { from_status: "OPEN", to_status: "ESCALATED", note: "Unsure", reviewed_by: "a-1", reviewed_at: "2026-12-19T09:00:00Z" },
      {
        from_status: "ESCALATED",
        to_status: "CLEARED",
        note: "Confirmed by HR",
        reviewed_by: "9f8e7d6c-0000-0000-0000-000000000000",
        reviewed_at: "2026-12-20T09:00:00Z",
      },
    ]);
    await show();
    const items = within(screen.getByRole("list", { name: "Review history" })).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0].textContent).toMatch(/Open.*Escalated.*You.*Unsure/);
    expect(items[1].textContent).toMatch(/Escalated.*Cleared.*User 9f8e7d6c.*Confirmed by HR/);
  });

  it("never shows a full account number in a note (NFR-003)", async () => {
    listReviews.mockResolvedValue([
      { from_status: "OPEN", to_status: "CLEARED", note: "Paid into 0123456789", reviewed_by: "a-1", reviewed_at: null },
    ]);
    await show(employee({ review_status: "CLEARED", review_note: "Account 0123456789 checked", reviewed_by: "a-1", reviewed_at: "2026-12-20T10:00:00Z" }));
    expect(document.body.textContent).not.toContain("0123456789");
    expect(screen.getAllByText(/\*{6}6789/).length).toBe(2);
  });

  it("shows a history error with a retry", async () => {
    listReviews.mockRejectedValueOnce(new ApiError(500, "Internal server error", "h-1")).mockResolvedValue([]);
    await show();
    expect(screen.getByRole("alert").textContent).toMatch(/reference h-1/);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Try again" })));
    expect(screen.getByText("No review decisions yet.")).toBeTruthy();
  });
});
