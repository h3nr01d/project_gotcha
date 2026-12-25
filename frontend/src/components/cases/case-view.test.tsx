// @vitest-environment jsdom
import { Suspense } from "react";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { employee } from "@/test/fixtures";

const getEmployee = vi.fn();
const getMe = vi.fn();
const listReviews = vi.fn();
const reviewEmployee = vi.fn();
const getReasonCodes = vi.fn();
vi.mock("@/lib/api", async (orig) => ({
  ...(await orig<typeof import("@/lib/api")>()),
  api: {
    getEmployee: (...a: unknown[]) => getEmployee(...a),
    getMe: (...a: unknown[]) => getMe(...a),
    listReviews: (...a: unknown[]) => listReviews(...a),
    reviewEmployee: (...a: unknown[]) => reviewEmployee(...a),
    getReasonCodes: (...a: unknown[]) => getReasonCodes(...a),
  },
}));

import { ApiError } from "@/lib/api";

import { CaseDetail, CaseView } from "./case-view";

beforeEach(() => {
  getMe.mockResolvedValue({ id: "a-1", roles: ["auditor"], review_actions: { OPEN: ["CLEARED", "CONFIRMED_GHOST", "ESCALATED"] } });
  listReviews.mockResolvedValue([]);
  getReasonCodes.mockResolvedValue({ CLEARED: [{ code: "CONFIRMED_BY_HR", label: "Confirmed by HR records" }] });
});

afterEach(() => {
  cleanup();
  for (const m of [getEmployee, getMe, listReviews, reviewEmployee, getReasonCodes]) m.mockReset();
});

describe("CaseDetail", () => {
  it("shows score, rule id, label, severity and evidence", () => {
    render(<CaseDetail employee={employee()} />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("EMP-A");
    expect(screen.getByText("95")).toBeTruthy();
    expect(screen.getByText("DR-004")).toBeTruthy();
    expect(screen.getByText(/Shared bank account/)).toBeTruthy();
    expect(screen.getByText("High")).toBeTruthy();
    expect(screen.getByText(/linked to 5 employees/)).toBeTruthy();
  });

  it("never shows a full account number, even if one arrives unmasked (NFR-003)", () => {
    const leaked = employee({
      bank_account: "0123456789",
      red_flags: [{ ...employee().red_flags[0], evidence: "Account 0123456789 linked to 5 employees" }],
    });
    const { container } = render(<CaseDetail employee={leaked} />);
    expect(container.textContent).not.toContain("0123456789");
    expect(screen.getAllByText(/\*{6}6789/).length).toBeGreaterThanOrEqual(2);
  });

  it("shows an unscored record without inventing a score", () => {
    render(<CaseDetail employee={employee({ fraud_score: null, classification: null, red_flags: [], rules: [] })} />);
    expect(screen.getByText("Not scored")).toBeTruthy();
    expect(screen.getByText("—")).toBeTruthy();
    expect(screen.getByText(/Example Department/)).toBeTruthy();
  });

  it("does not display the biometric id itself", () => {
    const { container } = render(<CaseDetail employee={employee({ biometric_id: "TEST-BIO-0001" })} />);
    expect(container.textContent).not.toContain("TEST-BIO-0001");
    expect(screen.getByText("Recorded")).toBeTruthy();
  });

  it("links back to the upload's cases", () => {
    render(<CaseDetail employee={employee()} />);
    expect(screen.getByRole("link", { name: "Cases" }).getAttribute("href")).toBe("/cases/up-1");
  });
});

describe("CaseView", () => {
  const renderView = async () => {
    let r!: ReturnType<typeof render>;
    await act(async () => {
      r = render(
      <Suspense fallback={<p>suspended</p>}>
        <CaseView params={Promise.resolve({ id: "emp-1" })} />
      </Suspense>,
    );
    });
    return r;
  };

  it("loads the employee by id", async () => {
    getEmployee.mockResolvedValue(employee());
    await renderView();
    expect(await screen.findByRole("heading", { level: 1, name: "EMP-A" })).toBeTruthy();
    expect(getEmployee).toHaveBeenCalledWith("emp-1");
  });

  it("shows a not-found message without a retry", async () => {
    getEmployee.mockRejectedValue(new ApiError(404, "Employee not found", "err-9"));
    await renderView();
    expect((await screen.findByRole("alert")).textContent).toMatch(/does not exist/);
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  });

  it("shows the error reference and retries on server errors", async () => {
    getEmployee.mockRejectedValueOnce(new ApiError(500, "Internal server error", "err-1")).mockResolvedValue(employee());
    await renderView();
    expect((await screen.findByRole("alert")).textContent).toMatch(/reference err-1/);
    screen.getByRole("button", { name: "Try again" }).click();
    expect(await screen.findByRole("heading", { level: 1, name: "EMP-A" })).toBeTruthy();
  });

  it("shows the saved decision on the page after a review (FR-024)", async () => {
    getEmployee.mockResolvedValue(employee());
    reviewEmployee.mockResolvedValue(
      employee({
        review_status: "CLEARED",
        review_reason: "CONFIRMED_BY_HR",
        review_note: "Matched HR file",
        reviewed_by: "a-1",
        reviewed_at: "2026-12-20T10:00:00Z",
      }),
    );
    await renderView();
    fireEvent.click(await screen.findByRole("button", { name: "Clear" }));
    fireEvent.change(screen.getByLabelText("Reason (required)"), { target: { value: "CONFIRMED_BY_HR" } });
    fireEvent.change(screen.getByLabelText("Note (required)"), { target: { value: "Matched HR file" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Save: Cleared" })));
    const header = screen.getByRole("banner");
    expect(within(header).getByText("Cleared")).toBeTruthy();
    expect(screen.getByText("Matched HR file")).toBeTruthy();
    expect(screen.getByText("Confirmed by HR records")).toBeTruthy();
    expect(screen.getByText("You")).toBeTruthy();
    expect(listReviews).toHaveBeenCalledTimes(2); // history fetched again after the save
  });

  it("fetches the case again when the reviewer reloads after a 409", async () => {
    getEmployee
      .mockResolvedValueOnce(employee())
      .mockResolvedValue(employee({ review_status: "ESCALATED", reviewed_by: "x-2", reviewed_at: "2026-12-20T09:00:00Z" }));
    reviewEmployee.mockRejectedValue(new ApiError(409, "The case changed", "e-1"));
    await renderView();
    fireEvent.click(await screen.findByRole("button", { name: "Clear" }));
    fireEvent.change(screen.getByLabelText("Reason (required)"), { target: { value: "CONFIRMED_BY_HR" } });
    fireEvent.change(screen.getByLabelText("Note (required)"), { target: { value: "Checked" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Save: Cleared" })));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Reload case" })));
    expect(await screen.findByText("This case is waiting for an approver.")).toBeTruthy();
    expect(getEmployee).toHaveBeenCalledTimes(2);
  });
});
